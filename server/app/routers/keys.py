"""Temporary group key endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_optional_user, require_active_user
from app.exceptions import ForbiddenError, NotFoundError
from app.models.enums import MembershipStatus, UserRoleCode
from app.models.identity import TrainerProfile, UserRole
from app.models.institution import TrainerScopeGrant
from app.models.session import StudentGroup, TrainingSession
from app.schemas.sessions import (
    GroupKeyCreate,
    GroupKeyResponse,
    KeyRedeemRequest,
    KeyRedeemResponse,
)
from app.services.keys import generate_group_key, redeem_group_key

router = APIRouter(tags=["keys"])


async def _get_trainer_profile(db: AsyncSession, current_user: Any) -> TrainerProfile:
    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == current_user.id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        raise ForbiddenError("No trainer profile found")
    return tp


async def _resolve_institution_for_group(
    db: AsyncSession, group_id: uuid.UUID
) -> tuple[TrainingSession, StudentGroup]:
    result = await db.execute(
        select(StudentGroup)
        .join(TrainingSession, StudentGroup.training_session_id == TrainingSession.id)
        .where(StudentGroup.id == group_id)
        .add_columns(TrainingSession)
    )
    row = result.first()
    if row is None:
        raise NotFoundError("StudentGroup", str(group_id))
    group, session = row[0], row[1]
    return session, group


async def _check_trainer_has_access(
    db: AsyncSession,
    trainer_profile_id: uuid.UUID,
    institution_id: uuid.UUID,
    session_id: uuid.UUID,
    group_id: uuid.UUID,
) -> None:
    """Verify trainer has at least one matching scope grant."""
    from sqlalchemy import or_

    grant = await db.execute(
        select(TrainerScopeGrant).where(
            TrainerScopeGrant.trainer_profile_id == trainer_profile_id,
            TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            TrainerScopeGrant.revoked_at.is_(None),
            or_(
                TrainerScopeGrant.institution_id == institution_id,
                TrainerScopeGrant.training_session_id == session_id,
                TrainerScopeGrant.student_group_id == group_id,
            ),
        )
    )
    if grant.scalar_one_or_none() is None:
        raise ForbiddenError("No active scope grant for this group")


@router.post("/groups/{group_id}/keys", response_model=GroupKeyResponse, status_code=201)
async def create_key(
    group_id: uuid.UUID,
    data: GroupKeyCreate,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Generate a temporary group key (trainer only)."""
    # Check Super Admin or trainer
    role_result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == current_user.id,
            UserRole.revoked_at.is_(None),
        )
    )
    roles = {r.role_code for r in role_result.scalars().all()}

    if UserRoleCode.SUPER_ADMIN in roles:
        session_obj, group = await _resolve_institution_for_group(db, group_id)
        institution_id = session_obj.institution_id
        # Prefer the Super Admin's own trainer profile for correct audit attribution.
        # Fall back to the first available trainer profile only if the Super Admin
        # has not been assigned a trainer profile (a known DB-schema constraint:
        # issued_by_trainer_id is NOT NULL on temporary_group_key).
        tp_result = await db.execute(
            select(TrainerProfile).where(TrainerProfile.user_id == current_user.id)
        )
        tp = tp_result.scalar_one_or_none()
        if tp is None:
            tp_result = await db.execute(select(TrainerProfile).limit(1))
            tp = tp_result.scalar_one_or_none()
        if tp is None:
            raise ForbiddenError("No trainer profile available")
        trainer_profile_id = tp.id
    else:
        tp = await _get_trainer_profile(db, current_user)
        session_obj, group = await _resolve_institution_for_group(db, group_id)
        await _check_trainer_has_access(
            db, tp.id, session_obj.institution_id, session_obj.id, group_id
        )
        trainer_profile_id = tp.id
        institution_id = session_obj.institution_id

    key, plaintext = await generate_group_key(db, group_id, trainer_profile_id, institution_id, data)

    # Return with plaintext value (only time it's visible)
    return GroupKeyResponse(
        id=key.id,
        student_group_id=key.student_group_id,
        key_value=plaintext,
        key_label=key.key_label,
        valid_from=key.valid_from,
        expires_at=key.expires_at,
        redemption_limit=key.redemption_limit,
        redemption_count=key.redemption_count,
        key_status=key.key_status.value,
        created_at=key.created_at,
    )


@router.post("/keys/redeem", response_model=KeyRedeemResponse, status_code=201)
async def redeem_key(
    data: KeyRedeemRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(get_optional_user),
) -> Any:
    """Redeem a group key. Accepts authenticated users (adds to group) or unauthenticated
    (creates account + enrolls). Pass Authorization header to identify existing users."""
    return await redeem_group_key(db, data, current_user)
