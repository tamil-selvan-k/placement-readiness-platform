"""Temporary group key generation and redemption service."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.enums import (
    AccessStatus,
    EntitlementType,
    KeyStatus,
    MembershipStatus,
    RedemptionContext,
)
from app.models.identity import AppUser, StudentProfile
from app.models.session import (
    GroupMembership,
    SessionEnrollment,
    StudentAccountEntitlement,
    StudentGroup,
    TemporaryGroupKey,
    TrainingSession,
)
from app.schemas.sessions import GroupKeyCreate, KeyRedeemRequest, KeyRedeemResponse

_IDEMPOTENCY_CONSTRAINT = "redemption_idempotency_key"


def _hash_key(value: str) -> str:
    """Hash a plaintext key value for storage."""
    return hashlib.sha256(value.encode()).hexdigest()


def _build_redeem_response(
    gm: GroupMembership,
    training_session_id: uuid.UUID,
    *,
    is_new_user: bool | None = None,
) -> KeyRedeemResponse:
    return KeyRedeemResponse(
        group_membership_id=gm.id,
        session_enrollment_id=gm.session_enrollment_id,
        student_group_id=gm.student_group_id,
        training_session_id=training_session_id,
        is_new_user=(
            gm.redemption_context == RedemptionContext.INITIAL_REGISTRATION
        ) if is_new_user is None else is_new_user,
    )


async def generate_group_key(
    db: AsyncSession,
    group_id: uuid.UUID,
    trainer_profile_id: uuid.UUID,
    institution_id: uuid.UUID,
    data: GroupKeyCreate,
) -> tuple[TemporaryGroupKey, str]:
    """Generate a temporary group key. Returns (key_row, plaintext_value)."""
    # Validate group belongs to institution
    result = await db.execute(
        select(StudentGroup)
        .join(TrainingSession, StudentGroup.training_session_id == TrainingSession.id)
        .where(
            StudentGroup.id == group_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if result.scalar_one_or_none() is None:
        raise NotFoundError("StudentGroup", str(group_id))

    plaintext = secrets.token_urlsafe(32)
    key_hash = _hash_key(plaintext)
    now = datetime.now(UTC)
    expires_at = now + timedelta(hours=data.valid_hours)

    key = TemporaryGroupKey(
        student_group_id=group_id,
        issued_by_trainer_id=trainer_profile_id,
        key_hash=key_hash,
        key_label=data.key_label,
        valid_from=now,
        expires_at=expires_at,
        redemption_limit=data.redemption_limit,
        redemption_count=0,
        key_status=KeyStatus.ACTIVE,
        created_at=now,
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return key, plaintext


async def redeem_group_key(
    db: AsyncSession,
    data: KeyRedeemRequest,
    current_user: AppUser | None,
) -> KeyRedeemResponse:
    """Atomically redeem a group key.

    - New user (current_user is None): auto-register, create membership, enroll, join group.
    - Existing user: add to group (check limits).
    """
    from app.models.institution import StudentInstitutionMembership
    from app.schemas.auth import RegisterRequest
    from app.services.auth import register_user
    from app.services.institutions import (
        create_institution_membership,
        get_active_membership,
    )

    # Idempotency: if the client sent a key and we already processed it, return
    # the original result without re-executing any side effects.
    #
    # For authenticated users we scope the lookup to their identity.
    # For unauthenticated/new-user callers we scope by email instead,
    # so retries get idempotent 201 rather than a ConflictError 409
    # from register_user, without risking cross-user data leakage.
    key_hash = _hash_key(data.key_value)
    if data.idempotency_key is not None:
        if current_user is not None:
            existing_gm_result = await db.execute(
                select(GroupMembership)
                .join(
                    SessionEnrollment,
                    GroupMembership.session_enrollment_id == SessionEnrollment.id,
                )
                .join(
                    StudentInstitutionMembership,
                    SessionEnrollment.student_institution_membership_id
                    == StudentInstitutionMembership.id,
                )
                .join(
                    StudentProfile,
                    StudentInstitutionMembership.student_profile_id == StudentProfile.id,
                )
                .where(
                    GroupMembership.redemption_idempotency_key == data.idempotency_key,
                    StudentProfile.user_id == current_user.id,
                )
            )
        elif data.email is not None:
            existing_gm_result = await db.execute(
                select(GroupMembership)
                .join(
                    SessionEnrollment,
                    GroupMembership.session_enrollment_id == SessionEnrollment.id,
                )
                .join(
                    StudentInstitutionMembership,
                    SessionEnrollment.student_institution_membership_id
                    == StudentInstitutionMembership.id,
                )
                .join(
                    StudentProfile,
                    StudentInstitutionMembership.student_profile_id == StudentProfile.id,
                )
                .join(
                    AppUser,
                    StudentProfile.user_id == AppUser.id,
                )
                .where(
                    GroupMembership.redemption_idempotency_key == data.idempotency_key,
                    AppUser.email == data.email,
                )
            )
        else:
            existing_gm_result = None

        if existing_gm_result is not None:
            existing_gm = existing_gm_result.scalar_one_or_none()
            if existing_gm is not None:
                original_key = await db.get(TemporaryGroupKey, existing_gm.joined_via_key_id)
                if original_key is not None and original_key.key_hash != key_hash:
                    raise ConflictError(
                        "Idempotency key was already used with a different group key"
                    )
                group_obj = await db.get(StudentGroup, existing_gm.student_group_id)
                if group_obj is None:
                    raise NotFoundError("StudentGroup", str(existing_gm.student_group_id))
                return _build_redeem_response(existing_gm, group_obj.training_session_id)
    key_result = await db.execute(
        select(TemporaryGroupKey)
        .where(TemporaryGroupKey.key_hash == key_hash)
        .with_for_update()
    )
    key = key_result.scalar_one_or_none()
    if key is None:
        raise NotFoundError("GroupKey", "provided value")

    # Validate key status
    now = datetime.now(UTC)
    if key.key_status == KeyStatus.REVOKED:
        raise ValidationError("Key has been revoked")
    if key.key_status == KeyStatus.EXPIRED or key.expires_at < now:
        if key.key_status != KeyStatus.EXPIRED:
            key.key_status = KeyStatus.EXPIRED
            await db.flush()
        raise ValidationError("Key has expired")
    if key.key_status == KeyStatus.EXHAUSTED:
        raise ValidationError("Key redemption limit has been reached")
    if key.redemption_limit is not None and key.redemption_count >= key.redemption_limit:
        key.key_status = KeyStatus.EXHAUSTED
        await db.flush()
        raise ValidationError("Key redemption limit has been reached")

    # Get group and session
    group = await db.get(StudentGroup, key.student_group_id)
    if group is None:
        raise NotFoundError("StudentGroup", str(key.student_group_id))
    session_obj = await db.get(TrainingSession, group.training_session_id)
    if session_obj is None:
        raise NotFoundError("TrainingSession", str(group.training_session_id))

    is_new_user = False

    # --- New user path ---
    if current_user is None:
        if not data.email or not data.password or not data.display_name:
            raise ValidationError(
                "email, password, and display_name are required to register a new user"
            )
        req = RegisterRequest(
            email=data.email,
            password=data.password,
            display_name=data.display_name,
        )
        current_user = await register_user(db, req, commit=False)
        is_new_user = True

    # Get student profile
    sp_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_user.id)
    )
    student_profile = sp_result.scalar_one_or_none()
    if student_profile is None:
        raise ValidationError("No student profile found for user")

    # --- Institution check (one-institution-at-a-time) ---
    existing_membership = await get_active_membership(db, student_profile.id)
    if (
        existing_membership is not None
        and existing_membership.institution_id != session_obj.institution_id
    ):
        raise ValidationError(
            "Student already has an active membership at a different institution. "
            "Transfer to the new institution first."
        )

    # --- Max 3 concurrent active group memberships ---
    count_result = await db.execute(
        select(func.count()).select_from(GroupMembership).where(
            GroupMembership.session_enrollment_id.in_(
                select(SessionEnrollment.id).where(
                    SessionEnrollment.student_institution_membership_id.in_(
                        select(StudentInstitutionMembership.id).where(
                            StudentInstitutionMembership.student_profile_id == student_profile.id
                        )
                    )
                )
            ),
            GroupMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    active_count = count_result.scalar_one()
    if active_count >= 3:
        raise ValidationError(
            "Maximum of 3 concurrent active group memberships reached"
        )

    # --- No duplicate active membership in same group ---
    dup_result = await db.execute(
        select(GroupMembership)
        .join(SessionEnrollment, GroupMembership.session_enrollment_id == SessionEnrollment.id)
        .join(
            StudentInstitutionMembership,
            SessionEnrollment.student_institution_membership_id == StudentInstitutionMembership.id,
        )
        .where(
            StudentInstitutionMembership.student_profile_id == student_profile.id,
            GroupMembership.student_group_id == key.student_group_id,
            GroupMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    if dup_result.scalar_one_or_none() is not None:
        raise ConflictError("Student already has an active membership in this group")

    # --- Create/get institution membership ---
    if existing_membership is None:
        from app.models.enums import MembershipSource

        membership = await create_institution_membership(
            db,
            student_profile.id,
            session_obj.institution_id,
            source=MembershipSource.REGISTRATION,
        )
    else:
        membership = existing_membership

    # --- Create/get session enrollment ---
    enroll_result = await db.execute(
        select(SessionEnrollment).where(
            SessionEnrollment.training_session_id == session_obj.id,
            SessionEnrollment.student_institution_membership_id == membership.id,
            SessionEnrollment.membership_status == MembershipStatus.ACTIVE,
        )
    )
    enrollment = enroll_result.scalar_one_or_none()
    if enrollment is None:
        enrollment = SessionEnrollment(
            training_session_id=session_obj.id,
            student_institution_membership_id=membership.id,
            membership_status=MembershipStatus.ACTIVE,
            enrolled_at=now,
            created_at=now,
        )
        db.add(enrollment)
        await db.flush()

    # --- Create group membership ---
    redemption_ctx = (
        RedemptionContext.INITIAL_REGISTRATION
        if is_new_user
        else RedemptionContext.EXISTING_ACCOUNT
    )
    group_membership = GroupMembership(
        student_group_id=key.student_group_id,
        session_enrollment_id=enrollment.id,
        membership_status=MembershipStatus.ACTIVE,
        joined_at=now,
        created_at=now,
        joined_via_key_id=key.id,
        redemption_context=redemption_ctx,
        redemption_idempotency_key=data.idempotency_key,
        redeemed_at=now,
    )
    db.add(group_membership)
    await db.flush()

    # --- Create student account entitlement (PLATFORM_ACCESS) ---
    entitlement = StudentAccountEntitlement(
        student_profile_id=student_profile.id,
        entitlement_type=EntitlementType.PLATFORM_ACCESS,
        starts_at=now,
        access_status=AccessStatus.ACTIVE,
    )
    db.add(entitlement)

    # --- Update key redemption count ---
    key.redemption_count = key.redemption_count + 1
    if key.redemption_limit is not None and key.redemption_count >= key.redemption_limit:
        key.key_status = KeyStatus.EXHAUSTED

    # Capture scalar IDs before commit/rollback — after rollback all ORM
    # objects are expired and accessing their attributes triggers a
    # synchronous lazy-load which raises MissingGreenlet in async sessions.
    current_user_id = current_user.id if current_user else None
    session_obj_id = session_obj.id

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        is_idempotency_race = (
            data.idempotency_key is not None
            and exc.orig is not None
            and _IDEMPOTENCY_CONSTRAINT in str(exc.orig)
        )
        if is_idempotency_race:
            # Always scope the recovery lookup to prevent cross-user
            # data leakage.  For authenticated users we filter by
            # user id; for new users we join through to AppUser and
            # verify that the winning row's email matches the request.
            recovery_query = (
                select(GroupMembership)
                .join(
                    SessionEnrollment,
                    GroupMembership.session_enrollment_id == SessionEnrollment.id,
                )
                .join(
                    StudentInstitutionMembership,
                    SessionEnrollment.student_institution_membership_id
                    == StudentInstitutionMembership.id,
                )
                .join(
                    StudentProfile,
                    StudentInstitutionMembership.student_profile_id
                    == StudentProfile.id,
                )
                .where(
                    GroupMembership.redemption_idempotency_key == data.idempotency_key,
                )
            )
            if not is_new_user:
                recovery_query = recovery_query.where(
                    StudentProfile.user_id == current_user_id
                )
            else:
                recovery_query = (
                    recovery_query
                    .join(AppUser, StudentProfile.user_id == AppUser.id)
                    .where(AppUser.email == data.email)
                )
            won_result = await db.execute(recovery_query)
            won_gm = won_result.scalar_one_or_none()
            if won_gm is not None:
                won_group = await db.get(StudentGroup, won_gm.student_group_id)
                return _build_redeem_response(
                    won_gm,
                    won_group.training_session_id if won_group else session_obj_id,
                )
        raise
    await db.refresh(group_membership)

    return _build_redeem_response(
        group_membership, session_obj.id, is_new_user=is_new_user,
    )
