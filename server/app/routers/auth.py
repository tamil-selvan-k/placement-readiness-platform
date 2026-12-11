"""Authentication endpoints: register, login, refresh, logout."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth import (
    _get_user_roles,
    authenticate_user,
    create_access_token,
    create_refresh_token,
    refresh_access_token,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Register a new user (default role: STUDENT)."""
    user = await register_user(db, data)
    # Fetch roles for response
    roles = await _get_user_roles(db, user.id)
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        roles=roles,
        account_status=user.account_status.value,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate and return JWT tokens."""
    user = await authenticate_user(db, data.email, data.password)
    roles = await _get_user_roles(db, user.id)
    return TokenResponse(
        access_token=create_access_token(user.id, roles),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Refresh access token using a valid refresh token."""
    return await refresh_access_token(db, data.refresh_token)


@router.post("/logout", status_code=200)
async def logout() -> dict[str, str]:
    """Logout (client should discard tokens)."""
    # In a full implementation, the refresh token would be added to a
    # revocation list in Redis.  For now we return success and rely on
    # the client to delete stored tokens.
    return {"message": "Logged out successfully"}
