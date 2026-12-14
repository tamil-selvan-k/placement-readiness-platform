"""Session schedule and attendance service."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import NotFoundError, ValidationError
from app.models.enums import AttendanceStatus, ScheduleStatus, ScheduleType
from app.models.session import (
    ScheduleAttendee,
    SessionSchedule,
    StudentGroup,
    TrainingSession,
)
from app.schemas.sessions import AttendanceMarkRequest, ScheduleCreate


async def create_schedule(
    db: AsyncSession,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
    data: ScheduleCreate,
) -> SessionSchedule:
    """Create a schedule for a session (tenant-scoped)."""
    # Validate session belongs to institution
    s_result = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if s_result.scalar_one_or_none() is None:
        raise NotFoundError("TrainingSession", str(session_id))

    # If student_group_id provided, validate it belongs to this session
    if data.student_group_id is not None:
        g_result = await db.execute(
            select(StudentGroup).where(
                StudentGroup.id == data.student_group_id,
                StudentGroup.training_session_id == session_id,
            )
        )
        if g_result.scalar_one_or_none() is None:
            raise ValidationError("StudentGroup does not belong to this session")

    try:
        schedule_type = ScheduleType(data.schedule_type)
    except ValueError as err:
        raise ValidationError(f"Invalid schedule_type: {data.schedule_type}") from err

    schedule = SessionSchedule(
        training_session_id=session_id,
        student_group_id=data.student_group_id,
        title=data.title,
        schedule_type=schedule_type,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        schedule_status=ScheduleStatus.SCHEDULED,
        created_at=datetime.now(timezone.utc),
    )
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    return schedule


async def get_schedule(
    db: AsyncSession,
    schedule_id: uuid.UUID,
    institution_id: uuid.UUID,
) -> SessionSchedule:
    """Get a schedule (tenant-scoped via session -> institution)."""
    result = await db.execute(
        select(SessionSchedule)
        .join(TrainingSession, SessionSchedule.training_session_id == TrainingSession.id)
        .where(
            SessionSchedule.id == schedule_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    s = result.scalar_one_or_none()
    if s is None:
        raise NotFoundError("SessionSchedule", str(schedule_id))
    return s


async def mark_attendance(
    db: AsyncSession,
    schedule_id: uuid.UUID,
    institution_id: uuid.UUID,
    marked_by_user_id: uuid.UUID,
    data: AttendanceMarkRequest,
) -> ScheduleAttendee:
    """Mark attendance for a schedule attendee."""
    # Validate schedule + institution
    await get_schedule(db, schedule_id, institution_id)

    try:
        status = AttendanceStatus(data.attendance_status)
    except ValueError as err:
        raise ValidationError(f"Invalid attendance_status: {data.attendance_status}") from err

    # Upsert attendance record
    existing = await db.execute(
        select(ScheduleAttendee).where(
            ScheduleAttendee.session_schedule_id == schedule_id,
            ScheduleAttendee.session_enrollment_id == data.session_enrollment_id,
        )
    )
    attendee = existing.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if attendee is None:
        attendee = ScheduleAttendee(
            session_schedule_id=schedule_id,
            session_enrollment_id=data.session_enrollment_id,
            attendance_status=status,
            marked_at=now,
            marked_by_user_id=marked_by_user_id,
            notes=data.notes,
        )
        db.add(attendee)
    else:
        attendee.attendance_status = status
        attendee.marked_at = now
        attendee.marked_by_user_id = marked_by_user_id
        attendee.notes = data.notes

    await db.commit()
    await db.refresh(attendee)
    return attendee


async def list_attendance(
    db: AsyncSession,
    schedule_id: uuid.UUID,
    institution_id: uuid.UUID,
) -> list[ScheduleAttendee]:
    """Get attendance records for a schedule (tenant-scoped)."""
    await get_schedule(db, schedule_id, institution_id)

    result = await db.execute(
        select(ScheduleAttendee)
        .where(ScheduleAttendee.session_schedule_id == schedule_id)
        .order_by(ScheduleAttendee.marked_at)
    )
    return list(result.scalars().all())
