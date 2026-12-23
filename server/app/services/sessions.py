"""Training session and student group services."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.enums import (
    AttemptStatus,
    GroupStatus,
    MembershipStatus,
    SessionStatus,
)
from app.models.institution import TrainerScopeGrant
from app.models.session import (
    GroupMembership,
    SessionEnrollment,
    StudentGroup,
    TrainingSession,
)
from app.schemas.sessions import GroupCreate, GroupPatch, SessionCreate, SessionPatch

# ----- Training sessions -----


async def create_session(
    db: AsyncSession,
    data: SessionCreate,
    trainer_profile_id: uuid.UUID,
) -> TrainingSession:
    """Create a training session. Trainer must have INSTITUTION scope for the institution."""
    session = TrainingSession(
        institution_id=data.institution_id,
        name=data.name,
        description=data.description,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        session_status=SessionStatus.ACTIVE,
        timezone=data.timezone,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def list_sessions(
    db: AsyncSession,
    institution_id: uuid.UUID,
) -> list[TrainingSession]:
    """List sessions for an institution (tenant-scoped)."""
    result = await db.execute(
        select(TrainingSession)
        .where(TrainingSession.institution_id == institution_id)
        .order_by(TrainingSession.created_at.desc())
    )
    return list(result.scalars().all())


async def list_sessions_for_trainer(
    db: AsyncSession,
    trainer_profile_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[TrainingSession]:
    """List sessions accessible via trainer scope grants."""
    # Sessions directly granted
    session_grants = await db.execute(
        select(TrainerScopeGrant).where(
            TrainerScopeGrant.trainer_profile_id == trainer_profile_id,
            TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            TrainerScopeGrant.revoked_at.is_(None),
            TrainerScopeGrant.training_session_id.is_not(None),
        )
    )
    session_ids = [g.training_session_id for g in session_grants.scalars().all()]

    # Also sessions from institution grants
    inst_grants = await db.execute(
        select(TrainerScopeGrant).where(
            TrainerScopeGrant.trainer_profile_id == trainer_profile_id,
            TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            TrainerScopeGrant.revoked_at.is_(None),
            TrainerScopeGrant.institution_id.is_not(None),
        )
    )
    inst_ids = [g.institution_id for g in inst_grants.scalars().all()]

    stmt = select(TrainingSession)
    conditions = []
    if session_ids:
        conditions.append(TrainingSession.id.in_(session_ids))
    if inst_ids:
        conditions.append(TrainingSession.institution_id.in_(inst_ids))

    if not conditions:
        return []

    from sqlalchemy import or_

    result = await db.execute(
        stmt.where(or_(*conditions))
        .order_by(TrainingSession.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_session(db: AsyncSession, session_id: uuid.UUID) -> TrainingSession:
    result = await db.execute(
        select(TrainingSession).where(TrainingSession.id == session_id)
    )
    s = result.scalar_one_or_none()
    if s is None:
        raise NotFoundError("TrainingSession", str(session_id))
    return s


async def patch_session(
    db: AsyncSession,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
    data: SessionPatch,
) -> TrainingSession:
    """Update a training session (tenant-scoped by institution_id)."""
    result = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise NotFoundError("TrainingSession", str(session_id))

    if data.name is not None:
        session.name = data.name
    if data.description is not None:
        session.description = data.description
    if data.session_status is not None:
        try:
            session.session_status = SessionStatus(data.session_status)
        except ValueError as err:
            raise ValidationError(f"Invalid session_status: {data.session_status}") from err
    if data.starts_at is not None:
        session.starts_at = data.starts_at
    if data.ends_at is not None:
        session.ends_at = data.ends_at
    session.updated_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(session)
    return session


# ----- Student groups -----


async def create_group(
    db: AsyncSession,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
    data: GroupCreate,
) -> StudentGroup:
    """Create a student group within a session. Name must be unique within session."""
    # Verify session belongs to institution
    session = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if session.scalar_one_or_none() is None:
        raise NotFoundError("TrainingSession", str(session_id))

    # Check name uniqueness
    existing = await db.execute(
        select(StudentGroup).where(
            StudentGroup.training_session_id == session_id,
            StudentGroup.name == data.name,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError(f"A group named '{data.name}' already exists in this session")

    group = StudentGroup(
        training_session_id=session_id,
        name=data.name,
        description=data.description,
        group_status=GroupStatus.ACTIVE,
        access_starts_at=data.access_starts_at,
        access_ends_at=data.access_ends_at,
        created_at=datetime.now(UTC),
    )
    db.add(group)
    await db.commit()
    await db.refresh(group)
    return group


async def list_groups(
    db: AsyncSession,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
) -> list[StudentGroup]:
    """List groups for a session (tenant-scoped)."""
    # Verify session belongs to institution
    session = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if session.scalar_one_or_none() is None:
        raise NotFoundError("TrainingSession", str(session_id))

    result = await db.execute(
        select(StudentGroup)
        .where(StudentGroup.training_session_id == session_id)
        .order_by(StudentGroup.created_at)
    )
    return list(result.scalars().all())


async def get_group(db: AsyncSession, group_id: uuid.UUID) -> StudentGroup:
    result = await db.execute(
        select(StudentGroup).where(StudentGroup.id == group_id)
    )
    g = result.scalar_one_or_none()
    if g is None:
        raise NotFoundError("StudentGroup", str(group_id))
    return g


async def patch_group(
    db: AsyncSession,
    group_id: uuid.UUID,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
    data: GroupPatch,
) -> StudentGroup:
    """Update a student group (tenant-scoped)."""
    result = await db.execute(
        select(StudentGroup)
        .join(TrainingSession, StudentGroup.training_session_id == TrainingSession.id)
        .where(
            StudentGroup.id == group_id,
            StudentGroup.training_session_id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    group = result.scalar_one_or_none()
    if group is None:
        raise NotFoundError("StudentGroup", str(group_id))

    if data.name is not None:
        # Check uniqueness
        dup = await db.execute(
            select(StudentGroup).where(
                StudentGroup.training_session_id == session_id,
                StudentGroup.name == data.name,
                StudentGroup.id != group_id,
            )
        )
        if dup.scalar_one_or_none() is not None:
            raise ConflictError(f"A group named '{data.name}' already exists in this session")
        group.name = data.name
    if data.description is not None:
        group.description = data.description
    if data.group_status is not None:
        try:
            group.group_status = GroupStatus(data.group_status)
        except ValueError as err:
            raise ValidationError(f"Invalid group_status: {data.group_status}") from err
    if data.access_starts_at is not None:
        group.access_starts_at = data.access_starts_at
    if data.access_ends_at is not None:
        group.access_ends_at = data.access_ends_at

    await db.commit()
    await db.refresh(group)
    return group


# ----- Group membership deactivation guard (4.8) -----


async def deactivate_group_membership(
    db: AsyncSession,
    group_membership_id: uuid.UUID,
    institution_id: uuid.UUID,
) -> GroupMembership:
    """Deactivate a group membership, checking for active interview attempts first."""
    from app.models.interview import InterviewAssignment, InterviewAttempt

    result = await db.execute(
        select(GroupMembership).where(GroupMembership.id == group_membership_id)
    )
    gm = result.scalar_one_or_none()
    if gm is None:
        raise NotFoundError("GroupMembership", str(group_membership_id))

    if gm.membership_status == MembershipStatus.ENDED:
        raise ValidationError("Group membership is already ended")

    # Tenant-scope check: group -> session -> institution
    group_result = await db.execute(
        select(StudentGroup)
        .join(TrainingSession, StudentGroup.training_session_id == TrainingSession.id)
        .where(
            StudentGroup.id == gm.student_group_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if group_result.scalar_one_or_none() is None:
        raise ForbiddenError("Group membership not accessible")

    # Check for active interview attempts linked to this group membership
    active_statuses = [AttemptStatus.IN_PROGRESS, AttemptStatus.PAUSED]
    attempt_check = await db.execute(
        select(InterviewAttempt)
        .join(
            InterviewAssignment,
            InterviewAttempt.interview_assignment_id == InterviewAssignment.id,
        )
        .where(
            InterviewAssignment.group_membership_id == group_membership_id,
            InterviewAttempt.attempt_status.in_(active_statuses),
        )
    )
    active_attempts = attempt_check.scalars().all()
    if active_attempts:
        ids = [str(a.id) for a in active_attempts]
        raise ValidationError(
            f"Cannot deactivate: student has active interview attempts: {', '.join(ids)}"
        )

    gm.membership_status = MembershipStatus.ENDED
    gm.left_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(gm)
    return gm


# ----- Enrollments -----


async def list_enrollments(
    db: AsyncSession,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
) -> list[SessionEnrollment]:
    """List session enrollments (tenant-scoped)."""
    result = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if result.scalar_one_or_none() is None:
        raise NotFoundError("TrainingSession", str(session_id))

    enroll_result = await db.execute(
        select(SessionEnrollment)
        .where(SessionEnrollment.training_session_id == session_id)
        .order_by(SessionEnrollment.enrolled_at.desc())
    )
    return list(enroll_result.scalars().all())
