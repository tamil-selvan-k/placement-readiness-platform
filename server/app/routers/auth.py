"""Authentication endpoints: register, login, refresh, logout.

Token strategy
--------------
access_token  — returned in JSON body (short-lived, 15 min).  Also set as an
                HTTP-only cookie so browser clients don't need to touch localStorage.
refresh_token — set as HTTP-only, Secure, SameSite=strict cookie ONLY.
                Never returned in the response body; JS cannot read it.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Cookie, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.dependencies import get_db
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth import (
    _get_user_roles,
    _resolve_institution_id,
    authenticate_user,
    create_access_token,
    create_refresh_token,
    refresh_access_token,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_REFRESH_COOKIE = "refresh_token"
_ACCESS_COOKIE = "access_token"


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    settings = get_settings()
    secure = settings.SECURE_COOKIES
    response.set_cookie(
        _ACCESS_COOKIE, access_token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True, samesite="strict", secure=secure,
    )
    response.set_cookie(
        _REFRESH_COOKIE, refresh_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        httponly=True, samesite="strict", secure=secure,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(_ACCESS_COOKIE, httponly=True, samesite="strict")
    response.delete_cookie(_REFRESH_COOKIE, httponly=True, samesite="strict")


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Register a new user (default role: STUDENT)."""
    user = await register_user(db, data)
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
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate and return tokens.

    access_token is in the JSON body.
    refresh_token is set as an HTTP-only cookie — not in the body.
    """
    user = await authenticate_user(db, data.email, data.password)
    roles = await _get_user_roles(db, user.id)
    institution_id = await _resolve_institution_id(db, user.id)
    access_token = create_access_token(user.id, roles, institution_id)
    refresh_token = create_refresh_token(user.id)
    _set_auth_cookies(response, access_token, refresh_token)
    return TokenResponse(access_token=access_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_token_cookie: str | None = Cookie(default=None, alias=_REFRESH_COOKIE),
) -> TokenResponse:
    """Refresh access token.

    Reads refresh_token from the HTTP-only cookie.  Returns a new access_token
    in the body and rotates both cookies (token rotation).
    """
    if refresh_token_cookie is None:
        from app.exceptions import UnauthorizedError
        raise UnauthorizedError("No refresh token cookie present")

    result = await refresh_access_token(db, refresh_token_cookie)
    # Rotate: issue a fresh refresh token so the old one cannot be reused
    new_refresh = create_refresh_token(
        _sub_from_token(refresh_token_cookie)
    )
    _set_auth_cookies(response, result.access_token, new_refresh)
    return TokenResponse(access_token=result.access_token)


def _sub_from_token(token: str) -> uuid.UUID:
    """Decode a JWT and return the subject as a UUID without hitting the DB."""
    from app.services.auth import decode_token
    payload = decode_token(token)
    return uuid.UUID(str(payload["sub"]))


@router.post("/logout", status_code=200)
async def logout(response: Response) -> dict[str, str]:
    """Logout — clears auth cookies.

    The access_token expires naturally (15 min).  The refresh_token cookie
    is cleared immediately so it cannot be used to issue new tokens.
    """
    _clear_auth_cookies(response)
    return {"message": "Logged out successfully"}
