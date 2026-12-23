"""Institution, membership, transfer, and trainer scope grant services."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.enums import (
    AttemptStatus,
    InstitutionStatus,
    MembershipSource,
    MembershipStatus,
    TrainerScopeRole,
    TrainerScopeType,
    TransferStatus,
)
from app.models.institution import (
    Institution,
    InstitutionTransferRequest,
    StudentInstitutionMembership,
    TrainerScopeGrant,
)
from app.schemas.institutions import (
    InstitutionCreate,
    InstitutionPatch,
    ScopeGrantCreate,
    TransferCreate,
    TransferPatch,
)

# ----- Institution -----


async def create_institution(
    db: AsyncSession, data: InstitutionCreate
) -> Institution:
    # Check slug uniqueness
    existing = await db.execute(
        select(Institution).where(Institution.slug == data.slug)
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError(f"Institution with slug '{data.slug}' already exists")

    institution = Institution(
        name=data.name,
        slug=data.slug,
        institution_type=data.institution_type,
        institution_status=InstitutionStatus.ACTIVE,
    )
    db.add(institution)
    await db.commit()
    await db.refresh(institution)
    return institution


async def list_institutions(
    db: AsyncSession,
    limit: int = 50,
    offset: int = 0,
) -> list[Institution]:
    result = await db.execute(
        select(Institution)
        .order_by(Institution.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_institution(db: AsyncSession, institution_id: uuid.UUID) -> Institution:
    result = await db.execute(
        select(Institution).where(Institution.id == institution_id)
    )
    inst = result.scalar_one_or_none()
    if inst is None:
        raise NotFoundError("Institution", str(institution_id))
    return inst


async def patch_institution(
    db: AsyncSession, institution_id: uuid.UUID, data: InstitutionPatch
) -> Institution:
    inst = await get_institution(db, institution_id)
    if data.name is not None:
        inst.name = data.name
    if data.institution_status is not None:
        try:
            inst.institution_status = InstitutionStatus(data.institution_status)
        except ValueError as err:
            raise ValidationError(f"Invalid institution_status: {data.institution_status}") from err
    if data.institution_type is not None:
        inst.institution_type = data.institution_type
    inst.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(inst)
    return inst


# ----- Student institution membership -----


async def get_active_membership(
    db: AsyncSession, student_profile_id: uuid.UUID
) -> StudentInstitutionMembership | None:
    result = await db.execute(
        select(StudentInstitutionMembership).where(
            StudentInstitutionMembership.student_profile_id == student_profile_id,
            StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    return result.scalar_one_or_none()


async def create_institution_membership(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
    institution_id: uuid.UUID,
    source: MembershipSource = MembershipSource.REGISTRATION,
) -> StudentInstitutionMembership:
    membership = StudentInstitutionMembership(
        student_profile_id=student_profile_id,
        institution_id=institution_id,
        starts_at=datetime.now(UTC),
        membership_status=MembershipStatus.ACTIVE,
        membership_source=source,
    )
    db.add(membership)
    await db.flush()
    return membership


# ----- Institution transfers -----


async def create_transfer_request(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
    data: TransferCreate,
) -> InstitutionTransferRequest:
    # Must have an active membership
    current = await get_active_membership(db, student_profile_id)
    if current is None:
        raise ValidationError("No active institution membership to transfer from")

    # Cannot transfer to the same institution
    if current.institution_id == data.target_institution_id:
        raise ValidationError("Target institution is the same as current institution")

    # Check target institution exists
    from app.services.institutions import get_institution as _get

    await _get(db, data.target_institution_id)

    # Check for pending transfer
    pending = await db.execute(
        select(InstitutionTransferRequest).where(
            InstitutionTransferRequest.from_membership_id == current.id,
            InstitutionTransferRequest.transfer_status == TransferStatus.PENDING,
        )
    )
    if pending.scalar_one_or_none() is not None:
        raise ConflictError("A pending transfer request already exists")

    transfer = InstitutionTransferRequest(
        from_membership_id=current.id,
        target_institution_id=data.target_institution_id,
        reason=data.reason,
        transfer_status=TransferStatus.PENDING,
    )
    db.add(transfer)
    await db.commit()
    await db.refresh(transfer)
    return transfer


async def list_transfer_requests(
    db: AsyncSession,
    status: TransferStatus | None = None,
) -> list[InstitutionTransferRequest]:
    stmt = select(InstitutionTransferRequest)
    if status is not None:
        stmt = stmt.where(InstitutionTransferRequest.transfer_status == status)
    stmt = stmt.order_by(InstitutionTransferRequest.submitted_at.desc()).limit(500)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def review_transfer_request(
    db: AsyncSession,
    transfer_id: uuid.UUID,
    reviewer_user_id: uuid.UUID,
    data: TransferPatch,
) -> InstitutionTransferRequest:
    result = await db.execute(
        select(InstitutionTransferRequest).where(
            InstitutionTransferRequest.id == transfer_id
        )
    )
    transfer = result.scalar_one_or_none()
    if transfer is None:
        raise NotFoundError("TransferRequest", str(transfer_id))

    if transfer.transfer_status != TransferStatus.PENDING:
        raise ValidationError("Transfer request is not in PENDING status")

    try:
        new_status = TransferStatus(data.transfer_status)
    except ValueError as err:
        raise ValidationError(f"Invalid transfer_status: {data.transfer_status}") from err

    if new_status not in (TransferStatus.APPROVED, TransferStatus.REJECTED):
        raise ValidationError("transfer_status must be APPROVED or REJECTED")

    if new_status == TransferStatus.APPROVED:
        # Pre-approval guard: block if student has active interview attempts
        from app.models.interview import InterviewAttempt

        active_statuses = [
            AttemptStatus.CREATED,
            AttemptStatus.READY,
            AttemptStatus.IN_PROGRESS,
            AttemptStatus.PAUSED,
        ]
        # Find the student_profile_id from the from_membership
        from_mb = await db.get(StudentInstitutionMembership, transfer.from_membership_id)
        if from_mb is None:
            raise ValidationError("Source membership not found")

        attempt_check = await db.execute(
            select(InterviewAttempt).where(
                InterviewAttempt.student_profile_id == from_mb.student_profile_id,
                InterviewAttempt.attempt_status.in_(active_statuses),
            )
        )
        active_attempts = attempt_check.scalars().all()
        if active_attempts:
            ids = [str(a.id) for a in active_attempts]
            raise ValidationError(
                f"Cannot approve transfer: student has active interview attempts: {', '.join(ids)}"
            )

        # End current membership, create new one
        from_mb.membership_status = MembershipStatus.ENDED
        from_mb.ends_at = datetime.now(UTC)

        new_membership = StudentInstitutionMembership(
            student_profile_id=from_mb.student_profile_id,
            institution_id=transfer.target_institution_id,
            starts_at=datetime.now(UTC),
            membership_status=MembershipStatus.ACTIVE,
            membership_source=MembershipSource.APPROVED_TRANSFER,
        )
        db.add(new_membership)
        await db.flush()
        transfer.resulting_membership_id = new_membership.id

    transfer.transfer_status = new_status
    transfer.reviewed_by_user_id = reviewer_user_id
    transfer.reviewed_at = datetime.now(UTC)
    transfer.decision_note = data.decision_note
    transfer.updated_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(transfer)
    return transfer


# ----- Trainer scope grants -----


async def grant_trainer_scope(
    db: AsyncSession,
    trainer_profile_id: uuid.UUID,
    assigned_by_user_id: uuid.UUID,
    data: ScopeGrantCreate,
) -> TrainerScopeGrant:
    try:
        scope_type = TrainerScopeType(data.scope_type)
    except ValueError as err:
        raise ValidationError(f"Invalid scope_type: {data.scope_type}") from err
    try:
        scope_role = TrainerScopeRole(data.scope_role)
    except ValueError as err:
        raise ValidationError(f"Invalid scope_role: {data.scope_role}") from err

    grant = TrainerScopeGrant(
        trainer_profile_id=trainer_profile_id,
        scope_type=scope_type,
        institution_id=data.institution_id,
        training_session_id=data.training_session_id,
        student_group_id=data.student_group_id,
        scope_role=scope_role,
        staff_number=data.staff_number,
        assigned_by_user_id=assigned_by_user_id,
        starts_at=datetime.now(UTC),
        grant_status=MembershipStatus.ACTIVE,
    )
    db.add(grant)
    await db.commit()
    await db.refresh(grant)
    return grant


async def list_trainer_scopes(
    db: AsyncSession, trainer_profile_id: uuid.UUID
) -> list[TrainerScopeGrant]:
    result = await db.execute(
        select(TrainerScopeGrant)
        .where(
            TrainerScopeGrant.trainer_profile_id == trainer_profile_id,
            TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            TrainerScopeGrant.revoked_at.is_(None),
        )
        .order_by(TrainerScopeGrant.created_at.desc())
    )
    return list(result.scalars().all())


async def revoke_trainer_scope(
    db: AsyncSession,
    trainer_profile_id: uuid.UUID,
    scope_id: uuid.UUID,
) -> TrainerScopeGrant:
    result = await db.execute(
        select(TrainerScopeGrant).where(
            TrainerScopeGrant.id == scope_id,
            TrainerScopeGrant.trainer_profile_id == trainer_profile_id,
        )
    )
    grant = result.scalar_one_or_none()
    if grant is None:
        raise NotFoundError("ScopeGrant", str(scope_id))
    if grant.grant_status != MembershipStatus.ACTIVE:
        raise ValidationError("Scope grant is not active")
    grant.grant_status = MembershipStatus.ENDED
    grant.revoked_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(grant)
    return grant
