"""User and profile management service."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import NotFoundError, ValidationError
from app.models.enums import AccountStatus
from app.models.identity import AppUser, StudentProfile, TrainerProfile, UserRole
from app.schemas.users import PatchUserMeRequest, UserStatusPatch


async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> AppUser:
    result = await db.execute(select(AppUser).where(AppUser.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise NotFoundError("User", str(user_id))
    return user


async def get_user_roles(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.revoked_at.is_(None),
        )
    )
    return [r.role_code.value for r in result.scalars().all()]


async def patch_user_me(
    db: AsyncSession,
    user: AppUser,
    data: PatchUserMeRequest,
) -> AppUser:
    if data.display_name is not None:
        user.display_name = data.display_name
    user.updated_at = datetime.now(UTC)
    # Update phone on student or trainer profile if present
    if data.phone_number is not None:
        sp_result = await db.execute(
            select(StudentProfile).where(StudentProfile.user_id == user.id)
        )
        sp = sp_result.scalar_one_or_none()
        if sp is not None:
            sp.phone_number = data.phone_number

        tp_result = await db.execute(
            select(TrainerProfile).where(TrainerProfile.user_id == user.id)
        )
        tp = tp_result.scalar_one_or_none()
        if tp is not None:
            tp.phone_number = data.phone_number

    await db.commit()
    await db.refresh(user)
    return user


async def list_users(
    db: AsyncSession,
    limit: int = 50,
    offset: int = 0,
) -> list[AppUser]:
    result = await db.execute(
        select(AppUser).order_by(AppUser.created_at.desc()).offset(offset).limit(limit)
    )
    return list(result.scalars().all())


async def patch_user_status(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: UserStatusPatch,
) -> AppUser:
    user = await get_user_by_id(db, user_id)
    try:
        user.account_status = AccountStatus(data.account_status)
    except ValueError as err:
        raise ValidationError(f"Invalid account_status: {data.account_status}") from err
    user.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(user)
    return user


async def get_student_profile(
    db: AsyncSession, user_id: uuid.UUID
) -> StudentProfile:
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    sp = result.scalar_one_or_none()
    if sp is None:
        raise NotFoundError("StudentProfile", str(user_id))
    return sp


async def get_trainer_profile(
    db: AsyncSession, user_id: uuid.UUID
) -> TrainerProfile:
    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == user_id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        raise NotFoundError("TrainerProfile", str(user_id))
    return tp
