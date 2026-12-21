"""Authentication endpoints: register, login, refresh, logout.

Token strategy
--------------
access_token  — returned in JSON body (short-lived, 15 min).  Also set as an
                HTTP-only cookie so browser clients don't need to touch localStorage.
refresh_token — set as HTTP-only, Secure, SameSite=strict cookie ONLY.
                Never returned in the response body; JS cannot read it.
"""

import contextlib
import time
import uuid
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, Cookie, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.dependencies import get_db, get_redis, require_active_user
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
    consume_refresh_jti,
    create_access_token,
    create_refresh_token,
    decode_token_no_verify_exp,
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
    secure = get_settings().SECURE_COOKIES
    response.delete_cookie(_ACCESS_COOKIE, httponly=True, samesite="strict", secure=secure)
    response.delete_cookie(_REFRESH_COOKIE, httponly=True, samesite="strict", secure=secure)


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
    redis: aioredis.Redis = Depends(get_redis),
    refresh_token_cookie: str | None = Cookie(default=None, alias=_REFRESH_COOKIE),
) -> TokenResponse:
    """Refresh access token.

    Reads refresh_token from the HTTP-only cookie.  Returns a new access_token
    in the body and rotates both cookies (token rotation).
    JTI tracking prevents refresh token reuse after rotation.
    """
    from app.exceptions import UnauthorizedError
    from app.services.auth import decode_token

    if refresh_token_cookie is None:
        raise UnauthorizedError("No refresh token cookie present")

    # Decode to extract JTI before making any state changes
    try:
        payload = decode_token(refresh_token_cookie)
    except Exception as exc:
        raise UnauthorizedError("Invalid refresh token") from exc

    jti = payload.get("jti")
    if not jti:
        # Tokens without JTI (issued before this fix) must be rejected — they
        # cannot be safely rotated without replay-attack protection.
        raise UnauthorizedError("Token already used")

    settings = get_settings()
    ttl = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    # Atomically consume JTI; False means it was already used (replay attack)
    consumed = await consume_refresh_jti(redis, str(jti), ttl)
    if not consumed:
        raise UnauthorizedError("Token already used")

    # V-09: Check whether a logout-all was issued after this token was minted.
    sub = payload.get("sub")
    iat = payload.get("iat")
    if sub and iat is not None:
        gen_key = f"user:token_gen:{sub}"
        try:
            gen_ts_raw = await redis.get(gen_key)
        except Exception:  # noqa: BLE001
            gen_ts_raw = None  # Redis unavailable — skip supersession check
        if gen_ts_raw is not None:
            try:
                if int(float(str(iat))) < int(str(gen_ts_raw)):
                    raise UnauthorizedError("Token has been superseded by a newer session")
            except (ValueError, TypeError):
                pass  # Corrupt key — allow through; the JTI consumed above is still safe

    result = await refresh_access_token(db, refresh_token_cookie)
    # Rotate: use the already-decoded sub to avoid a third decode
    sub = uuid.UUID(str(payload["sub"]))
    new_refresh = create_refresh_token(sub)
    _set_auth_cookies(response, result.access_token, new_refresh)
    return TokenResponse(access_token=result.access_token)


def _sub_from_token(token: str) -> uuid.UUID:
    """Decode a JWT and return the subject as a UUID without hitting the DB."""
    from app.services.auth import decode_token
    payload = decode_token(token)
    return uuid.UUID(str(payload["sub"]))


@router.post("/logout-all", status_code=200)
async def logout_all(
    response: Response,
    redis: aioredis.Redis = Depends(get_redis),
    current_user: Any = Depends(require_active_user),
    access_token_cookie: str | None = Cookie(default=None, alias=_ACCESS_COOKIE),
) -> dict[str, str]:
    """Revoke all refresh tokens issued to the current user.

    VULN-10 fix: Uses ``require_active_user`` (which chains through
    ``get_current_user``) so only currently valid, non-revoked tokens can
    trigger a logout-all.  Previously used ``decode_token_no_verify_exp``
    which accepted expired and revoked tokens.

    Writes a generation timestamp to Redis (``user:token_gen:{user_id}``).
    Any refresh token whose ``iat`` is older than this timestamp will be
    rejected at the ``POST /auth/refresh`` endpoint.  This allows users to
    invalidate all existing sessions (e.g. after a suspected account compromise).
    The current access token JTI is also added to the revocation list.
    Both auth cookies are cleared.
    """
    user_id = str(current_user.id)

    settings = get_settings()
    ttl = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    now_ts = int(time.time())

    # Invalidate all refresh tokens older than now
    # Redis unavailable — cookies still cleared below
    with contextlib.suppress(Exception):  # noqa: BLE001
        await redis.set(f"user:token_gen:{user_id}", str(now_ts), ex=ttl)

    # Also revoke the current access token JTI.  The cookie was already fully
    # validated by require_active_user; re-decode here only to extract jti/exp.
    if access_token_cookie:
        try:
            payload = decode_token_no_verify_exp(access_token_cookie)
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti and exp is not None:
                remaining_ttl = max(0, int(float(str(exp))) - now_ts)
                if remaining_ttl > 0:
                    await redis.set(f"access:revoked:{jti}", "1", ex=remaining_ttl)
        except Exception:
            pass  # Best-effort; generation timestamp above already invalidates all

    _clear_auth_cookies(response)
    return {"message": "All sessions revoked"}


@router.post("/logout", status_code=200)
async def logout(
    response: Response,
    redis: aioredis.Redis = Depends(get_redis),
    access_token_cookie: str | None = Cookie(default=None, alias=_ACCESS_COOKIE),
) -> dict[str, str]:
    """Logout — revokes the access token JTI and clears auth cookies.

    The access_token JTI is added to the Redis revocation list so the token
    cannot be used for the remainder of its TTL (up to 15 min), even if an
    attacker has captured it.  The refresh_token cookie is cleared immediately.
    """
    # V-05: Revoke the access token JTI before clearing cookies.
    if access_token_cookie:
        try:
            payload = decode_token_no_verify_exp(access_token_cookie)
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti and exp is not None:
                remaining_ttl = max(0, int(float(str(exp))) - int(time.time()))
                if remaining_ttl > 0:
                    await redis.set(f"access:revoked:{jti}", "1", ex=remaining_ttl)
        except Exception:
            pass  # Best-effort; never let revocation failure block logout

    _clear_auth_cookies(response)
    return {"message": "Logged out successfully"}
