"""FastAPI dependency factories."""

import uuid
from collections.abc import AsyncGenerator, Callable
from functools import lru_cache
from typing import Any

import redis.asyncio as aioredis
from fastapi import Cookie, Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_async_session
from app.exceptions import ForbiddenError, UnauthorizedError


@lru_cache
def _get_redis_pool() -> aioredis.Redis:
    settings = get_settings()
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)  # type: ignore[no-untyped-call, no-any-return]


async def get_redis() -> aioredis.Redis:
    """Return the shared async Redis client."""
    return _get_redis_pool()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session for request lifetime."""
    async for session in get_async_session():
        yield session


async def get_current_user(
    authorization: str | None = Header(default=None),
    access_token: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> Any:
    """Extract and validate JWT from HTTP-only cookie or Authorization header.

    Cookie takes precedence (browsers send it automatically); the Bearer header
    is accepted as a fallback for API clients (mobile apps, CLI tools).
    After signature/expiry validation the token's JTI is checked against the
    Redis revocation list so that logged-out tokens are immediately rejected.
    """
    if access_token:
        token = access_token
    elif authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ")
    else:
        raise UnauthorizedError("Missing or invalid authentication credentials")

    from app.services.auth import decode_token

    try:
        payload = decode_token(token)
    except Exception as exc:
        raise UnauthorizedError("Invalid or expired token") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type")

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Invalid token payload")

    try:
        user_uuid = uuid.UUID(str(user_id))
    except (ValueError, AttributeError) as exc:
        raise UnauthorizedError("Invalid token payload: sub is not a valid UUID") from exc

    # V-05: Reject tokens whose JTI has been added to the revocation list (e.g. on logout).
    # Fail closed when Redis is unavailable; revocation state cannot be verified.
    jti = payload.get("jti")
    if jti:
        try:
            revoked = await redis.exists(f"access:revoked:{jti}")
            if revoked:
                raise UnauthorizedError("Token has been revoked")
        except UnauthorizedError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise UnauthorizedError("Session revocation check is unavailable") from exc

    from app.models.identity import AppUser

    result = await db.execute(select(AppUser).where(AppUser.id == user_uuid))
    user = result.scalar_one_or_none()

    if user is None:
        raise UnauthorizedError("User not found")

    return user


def require_role(*roles: str) -> Callable[..., Any]:
    """Dependency factory that checks the current user has one of the required roles."""

    async def _check_role(
        current_user: Any = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> Any:
        from app.models.identity import UserRole

        result = await db.execute(
            select(UserRole).where(
                UserRole.user_id == current_user.id,
                UserRole.revoked_at.is_(None),
            )
        )
        user_roles = result.scalars().all()
        user_role_codes = {r.role_code.value for r in user_roles}

        if not user_role_codes.intersection(roles):
            raise ForbiddenError("Insufficient role permissions")

        return current_user

    return _check_role


async def require_active_user(
    current_user: Any = Depends(get_current_user),
) -> Any:
    """Check that the current user's account_status is ACTIVE."""
    from app.models.enums import AccountStatus

    if current_user.account_status != AccountStatus.ACTIVE:
        raise ForbiddenError("Account is not active")
    return current_user


async def get_optional_user(
    authorization: str | None = Header(default=None),
    access_token: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> Any | None:
    """Return current user if cookie or Authorization header is present, else None.

    Applies the same JTI revocation check as :func:`get_current_user` so that
    a logged-out token cannot be replayed through optional-auth routes.
    """
    if access_token:
        token = access_token
    elif authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ")
    else:
        return None

    from app.services.auth import decode_token

    try:
        payload = decode_token(token)
    except Exception:
        return None

    if payload.get("type") != "access":
        return None

    user_id = payload.get("sub")
    if not user_id:
        return None

    try:
        user_uuid = uuid.UUID(str(user_id))
    except (ValueError, AttributeError):
        return None

    # Reject tokens whose JTI has been added to the revocation list (e.g. on logout).
    # Fails CLOSED: if Redis is unavailable and we cannot verify the JTI has not
    # been revoked (e.g. the user logged out), return None rather than allowing a
    # potentially revoked token through on optional-auth routes.
    jti = payload.get("jti")
    if jti:
        try:
            revoked = await redis.exists(f"access:revoked:{jti}")
            if revoked:
                return None
        except Exception:  # noqa: BLE001
            return None  # Fail closed: optional authentication is unavailable.

    from app.models.identity import AppUser

    result = await db.execute(select(AppUser).where(AppUser.id == user_uuid))
    return result.scalar_one_or_none()


def require_scope(scope_type: str, entity_id: uuid.UUID) -> Callable[..., Any]:
    """Dependency factory that checks the current user has an active
    ``trainer_scope_grant`` matching the given *scope_type* and *entity_id*.

    Super Admin users bypass the check entirely.
    """

    async def _check_scope(
        current_user: Any = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> Any:
        from app.models.enums import MembershipStatus, TrainerScopeType, UserRoleCode
        from app.models.identity import TrainerProfile, UserRole
        from app.models.institution import TrainerScopeGrant

        # --- Super Admin bypass ---
        role_result = await db.execute(
            select(UserRole).where(
                UserRole.user_id == current_user.id,
                UserRole.revoked_at.is_(None),
            )
        )
        user_roles = role_result.scalars().all()
        user_role_codes = {r.role_code for r in user_roles}
        if UserRoleCode.SUPER_ADMIN in user_role_codes:
            return current_user

        # --- Resolve trainer_profile ---
        tp_result = await db.execute(
            select(TrainerProfile).where(TrainerProfile.user_id == current_user.id)
        )
        trainer_profile = tp_result.scalar_one_or_none()
        if trainer_profile is None:
            raise ForbiddenError("No trainer profile found for the current user")

        # --- Map scope_type string to the appropriate column ---
        scope_enum = TrainerScopeType(scope_type)
        entity_col_map = {
            TrainerScopeType.INSTITUTION: TrainerScopeGrant.institution_id,
            TrainerScopeType.SESSION: TrainerScopeGrant.training_session_id,
            TrainerScopeType.GROUP: TrainerScopeGrant.student_group_id,
        }
        entity_col = entity_col_map.get(scope_enum)
        if entity_col is None:
            raise ForbiddenError(f"Unknown scope type: {scope_type}")

        grant_result = await db.execute(
            select(TrainerScopeGrant).where(
                TrainerScopeGrant.trainer_profile_id == trainer_profile.id,
                TrainerScopeGrant.scope_type == scope_enum,
                entity_col == entity_id,
                TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
                TrainerScopeGrant.revoked_at.is_(None),
            )
        )
        grant = grant_result.scalar_one_or_none()
        if grant is None:
            raise ForbiddenError("No active scope grant matches the requested resource")

        return current_user

    return _check_scope
