"""User and profile management endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user, require_role
from app.schemas.users import (
    PatchUserMeRequest,
    StudentProfileResponse,
    UserMeResponse,
    UserResponse,
    UserStatusPatch,
)
from app.services.auth import _resolve_institution_id
from app.services.users import (
    get_student_profile,
    get_user_roles,
    list_users,
    patch_user_me,
    patch_user_status,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserMeResponse)
async def get_me(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get current user profile."""
    roles = await get_user_roles(db, current_user.id)
    institution_id = await _resolve_institution_id(db, current_user.id)
    return UserMeResponse(
        id=current_user.id,
        email=current_user.email,
        display_name=current_user.display_name,
        account_status=current_user.account_status.value,
        roles=roles,
        institution_id=institution_id,
        created_at=current_user.created_at,
    )


@router.patch("/me", response_model=UserMeResponse)
async def update_me(
    data: PatchUserMeRequest,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Update current user display name and phone number."""
    user = await patch_user_me(db, current_user, data)
    roles = await get_user_roles(db, user.id)
    institution_id = await _resolve_institution_id(db, user.id)
    return UserMeResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        account_status=user.account_status.value,
        roles=roles,
        institution_id=institution_id,
        created_at=user.created_at,
    )


@router.get("/me/student-profile", response_model=StudentProfileResponse)
async def get_my_student_profile(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get the student profile for the current user."""
    return await get_student_profile(db, current_user.id)


# --- Super Admin endpoints ---


@router.get("", response_model=list[UserResponse])
async def list_all_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List all users (Super Admin only)."""
    return await list_users(db, limit=limit, offset=offset)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: uuid.UUID,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get a user by ID (Super Admin only)."""
    from app.services.users import get_user_by_id

    return await get_user_by_id(db, user_id)


@router.patch("/{user_id}/status", response_model=UserResponse)
async def update_user_status(
    user_id: uuid.UUID,
    data: UserStatusPatch,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Update a user's account status (Super Admin only)."""
    return await patch_user_status(db, user_id, data)
