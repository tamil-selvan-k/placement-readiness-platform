"""Training session, group, enrollment, schedule, attendance, and import endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user
from app.exceptions import ForbiddenError, NotFoundError
from app.models.enums import MembershipStatus, UserRoleCode
from app.models.identity import TrainerProfile, UserRole
from app.models.session import TrainingSession
from app.schemas.sessions import (
    AttendanceMarkRequest,
    AttendanceResponse,
    EnrollmentResponse,
    GroupCreate,
    GroupMembershipDeactivateResponse,
    GroupPatch,
    GroupResponse,
    ImportJobResponse,
    ImportPreviewResponse,
    MyGroupMembershipResponse,
    ScheduleCreate,
    ScheduleResponse,
    SessionCreate,
    SessionPatch,
    SessionResponse,
)
from app.services.entitlements import get_my_entitlements
from app.services.imports import execute_import, upload_import_csv
from app.services.schedules import create_schedule, list_attendance, mark_attendance
from app.services.sessions import (
    create_group,
    create_session,
    deactivate_group_membership,
    get_group,
    get_session,
    list_enrollments,
    list_groups,
    list_sessions_for_trainer,
    patch_group,
    patch_session,
)

router = APIRouter(tags=["sessions"])


async def _resolve_trainer(db: AsyncSession, current_user: Any) -> TrainerProfile:
    """Resolve the TrainerProfile for the current user, or raise ForbiddenError."""
    # Check if Super Admin (bypass trainer profile check for listing)
    role_result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == current_user.id,
            UserRole.revoked_at.is_(None),
        )
    )
    roles = {r.role_code for r in role_result.scalars().all()}
    if UserRoleCode.SUPER_ADMIN in roles:
        return None  # type: ignore[return-value]

    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == current_user.id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        raise ForbiddenError("No trainer profile found")
    return tp


async def _get_trainer_institution(
    db: AsyncSession, current_user: Any, institution_id: uuid.UUID
) -> uuid.UUID:
    """Return institution_id if trainer has access, raise ForbiddenError otherwise."""
    from app.models.institution import TrainerScopeGrant

    role_result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == current_user.id,
            UserRole.revoked_at.is_(None),
        )
    )
    roles = {r.role_code for r in role_result.scalars().all()}
    if UserRoleCode.SUPER_ADMIN in roles:
        return institution_id

    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == current_user.id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        raise ForbiddenError("No trainer profile found")

    # Check institution grant
    grant = await db.execute(
        select(TrainerScopeGrant).where(
            TrainerScopeGrant.trainer_profile_id == tp.id,
            TrainerScopeGrant.institution_id == institution_id,
            TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            TrainerScopeGrant.revoked_at.is_(None),
        )
    )
    if grant.scalar_one_or_none() is None:
        raise ForbiddenError("No active scope grant for this institution")
    return institution_id


# ----- Training sessions -----


@router.post("/sessions", response_model=SessionResponse, status_code=201)
async def create(
    data: SessionCreate,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a training session (trainer with INSTITUTION scope)."""
    await _get_trainer_institution(db, current_user, data.institution_id)

    tp = await _resolve_trainer(db, current_user)
    trainer_profile_id = tp.id if tp is not None else uuid.uuid4()

    return await create_session(db, data, trainer_profile_id)


@router.get("/sessions", response_model=list[SessionResponse])
async def list_all(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List sessions accessible to the current trainer."""
    tp = await _resolve_trainer(db, current_user)
    if tp is None:
        # Super Admin: return all sessions (not in scope, skip for now)
        from app.models.session import TrainingSession

        result = await db.execute(
            select(TrainingSession)
            .order_by(TrainingSession.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())
    return await list_sessions_for_trainer(db, tp.id, limit=limit, offset=offset)


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_one(
    session_id: uuid.UUID,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Retrieve a single training session.

    - STUDENT: forbidden — session management is trainer/admin only.
    - TRAINER (ADMIN): allowed only for sessions within their institution.
    - SUPER_ADMIN: unrestricted access.
    """
    role_result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == current_user.id,
            UserRole.revoked_at.is_(None),
        )
    )
    roles = {r.role_code for r in role_result.scalars().all()}

    if UserRoleCode.STUDENT in roles and UserRoleCode.SUPER_ADMIN not in roles and UserRoleCode.ADMIN not in roles:
        raise ForbiddenError("Session details are not accessible to students")

    session = await get_session(db, session_id)

    if UserRoleCode.SUPER_ADMIN not in roles:
        # TRAINER/ADMIN: enforce institution scope
        tp = await _resolve_trainer(db, current_user)
        if tp is None:
            # Should not happen since SUPER_ADMIN was already handled, but be safe
            raise ForbiddenError("No trainer profile found")
        from app.models.enums import MembershipStatus
        from app.models.institution import TrainerScopeGrant

        grant = await db.execute(
            select(TrainerScopeGrant).where(
                TrainerScopeGrant.trainer_profile_id == tp.id,
                TrainerScopeGrant.institution_id == session.institution_id,
                TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
                TrainerScopeGrant.revoked_at.is_(None),
            )
        )
        if grant.scalar_one_or_none() is None:
            raise ForbiddenError("No active scope grant for this institution")

    return session


@router.patch("/sessions/{session_id}", response_model=SessionResponse)
async def update(
    session_id: uuid.UUID,
    data: SessionPatch,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Update a training session."""
    session = await get_session(db, session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    return await patch_session(db, session_id, session.institution_id, data)


# ----- My group memberships (student self-service) -----


@router.get("/groups/me", response_model=list[MyGroupMembershipResponse])
async def get_my_group_memberships(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return all group memberships for the authenticated student.

    Intentionally cross-institution: a student may hold memberships in multiple
    institutions simultaneously (e.g. transfer in progress). This is a
    student-self-service view of *their own* records only — the join is scoped
    to the student's own StudentProfile, so no cross-student data leaks.
    For institution-scoped admin queries use the trainer/admin sessions endpoints.
    """
    import sqlalchemy as _sa

    from app.models.identity import StudentProfile
    from app.models.institution import Institution, StudentInstitutionMembership
    from app.models.session import GroupMembership, SessionEnrollment, StudentGroup

    sp_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_user.id)
    )
    sp = sp_result.scalar_one_or_none()
    if sp is None:
        return []

    rows = await db.execute(
        select(
            GroupMembership.id,
            StudentGroup.name.label("group_name"),
            TrainingSession.name.label("session_name"),
            Institution.name.label("institution_name"),
            StudentGroup.access_starts_at,
            StudentGroup.access_ends_at,
            GroupMembership.membership_status,
        )
        .join(StudentGroup, GroupMembership.student_group_id == StudentGroup.id)
        .join(SessionEnrollment, GroupMembership.session_enrollment_id == SessionEnrollment.id)
        .join(TrainingSession, StudentGroup.training_session_id == TrainingSession.id)
        .join(
            StudentInstitutionMembership,
            SessionEnrollment.student_institution_membership_id == StudentInstitutionMembership.id,
        )
        .join(Institution, TrainingSession.institution_id == Institution.id)
        .where(StudentInstitutionMembership.student_profile_id == sp.id)
        .order_by(_sa.desc(GroupMembership.id))
    )
    return [
        MyGroupMembershipResponse(
            id=r.id,
            group_name=r.group_name,
            session_name=r.session_name,
            institution_name=r.institution_name,
            access_starts_at=r.access_starts_at,
            access_ends_at=r.access_ends_at,
            status=r.membership_status.value if hasattr(r.membership_status, "value") else str(r.membership_status),
        )
        for r in rows.all()
    ]


# ----- Student groups -----


@router.post("/sessions/{session_id}/groups", response_model=GroupResponse, status_code=201)
async def create_group_ep(
    session_id: uuid.UUID,
    data: GroupCreate,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a student group within a session."""
    session = await get_session(db, session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    return await create_group(db, session_id, session.institution_id, data)


@router.get("/sessions/{session_id}/groups", response_model=list[GroupResponse])
async def list_groups_ep(
    session_id: uuid.UUID,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List groups for a session."""
    session = await get_session(db, session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    return await list_groups(db, session_id, session.institution_id)


@router.patch("/groups/{group_id}", response_model=GroupResponse)
async def update_group(
    group_id: uuid.UUID,
    data: GroupPatch,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Update a student group."""
    group = await get_group(db, group_id)
    session = await get_session(db, group.training_session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    return await patch_group(db, group_id, group.training_session_id, session.institution_id, data)


@router.delete("/groups/{group_id}/members/{group_membership_id}", response_model=GroupMembershipDeactivateResponse)
async def deactivate_member(
    group_id: uuid.UUID,
    group_membership_id: uuid.UUID,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Deactivate a group membership (checks for active interview attempts)."""
    group = await get_group(db, group_id)
    session = await get_session(db, group.training_session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    gm = await deactivate_group_membership(db, group_membership_id, session.institution_id)
    return GroupMembershipDeactivateResponse(
        group_membership_id=gm.id,
        membership_status=gm.membership_status.value,
        left_at=gm.left_at,
    )


# ----- Session enrollments -----


@router.get("/sessions/{session_id}/enrollments", response_model=list[EnrollmentResponse])
async def list_enrollments_ep(
    session_id: uuid.UUID,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List enrollments for a session (trainer scope)."""
    session = await get_session(db, session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    return await list_enrollments(db, session_id, session.institution_id)


# ----- Schedules -----


@router.post("/sessions/{session_id}/schedules", response_model=ScheduleResponse, status_code=201)
async def create_schedule_ep(
    session_id: uuid.UUID,
    data: ScheduleCreate,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a schedule for a session."""
    session = await get_session(db, session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    return await create_schedule(db, session_id, session.institution_id, data)


@router.post("/schedules/{schedule_id}/attendance", response_model=AttendanceResponse, status_code=201)
async def mark_attendance_ep(
    schedule_id: uuid.UUID,
    data: AttendanceMarkRequest,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Mark attendance for a schedule attendee."""
    from app.models.session import SessionSchedule

    sched_result = await db.execute(
        select(SessionSchedule)
        .join(TrainingSession, SessionSchedule.training_session_id == TrainingSession.id)
        .where(SessionSchedule.id == schedule_id)
        .add_columns(TrainingSession.institution_id)
    )
    row = sched_result.first()
    if row is None:
        raise NotFoundError("Schedule", str(schedule_id))
    institution_id = row[1]
    await _get_trainer_institution(db, current_user, institution_id)
    return await mark_attendance(db, schedule_id, institution_id, current_user.id, data)


@router.get("/schedules/{schedule_id}/attendance", response_model=list[AttendanceResponse])
async def get_attendance_ep(
    schedule_id: uuid.UUID,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get attendance records for a schedule."""
    from app.models.session import SessionSchedule

    sched_result = await db.execute(
        select(SessionSchedule)
        .join(TrainingSession, SessionSchedule.training_session_id == TrainingSession.id)
        .where(SessionSchedule.id == schedule_id)
        .add_columns(TrainingSession.institution_id)
    )
    row = sched_result.first()
    if row is None:
        raise NotFoundError("Schedule", str(schedule_id))
    institution_id = row[1]
    await _get_trainer_institution(db, current_user, institution_id)
    return await list_attendance(db, schedule_id, institution_id)


# ----- Import -----


@router.post("/sessions/{session_id}/import", response_model=ImportPreviewResponse, status_code=201)
async def import_preview(
    session_id: uuid.UUID,
    file: UploadFile,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Upload CSV, validate, and return a preview."""
    session = await get_session(db, session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    tp = await _resolve_trainer(db, current_user)
    trainer_profile_id = tp.id if tp is not None else uuid.uuid4()
    return await upload_import_csv(
        db, session_id, session.institution_id, trainer_profile_id, file
    )


@router.post(
    "/sessions/{session_id}/import/{job_id}/execute",
    response_model=ImportJobResponse,
    status_code=200,
)
async def import_execute(
    session_id: uuid.UUID,
    job_id: uuid.UUID,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Execute a previously created import job."""
    session = await get_session(db, session_id)
    await _get_trainer_institution(db, current_user, session.institution_id)
    tp = await _resolve_trainer(db, current_user)
    trainer_profile_id = tp.id if tp is not None else uuid.uuid4()
    return await execute_import(
        db, session_id, session.institution_id, job_id, trainer_profile_id
    )


# ----- Entitlements -----

entitlements_router = APIRouter(tags=["entitlements"])


@entitlements_router.get("/entitlements/me")
async def get_my_entitlements_ep(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get student account entitlements for the current user."""
    from app.models.identity import StudentProfile

    sp_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_user.id)
    )
    sp = sp_result.scalar_one_or_none()
    if sp is None:
        raise NotFoundError("StudentProfile", str(current_user.id))
    return await get_my_entitlements(db, sp.id)
