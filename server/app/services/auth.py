"""Authentication service: password hashing, JWT tokens, user registration/login."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    import redis.asyncio as aioredis

from app.config import get_settings
from app.exceptions import ConflictError, UnauthorizedError
from app.models.enums import AccountStatus, ProfileStatus, UserRoleCode
from app.models.identity import AppUser, StudentProfile, UserRole
from app.schemas.auth import RegisterRequest, TokenResponse

logger = logging.getLogger(__name__)

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_settings = get_settings()


def hash_password(password: str) -> str:
    """Hash a plaintext password."""
    result: str = _pwd_context.hash(password)
    return result


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against a hash."""
    result: bool = _pwd_context.verify(plain, hashed)
    return result


def create_access_token(
    user_id: uuid.UUID,
    roles: list[str],
    institution_id: uuid.UUID | None = None,
) -> str:
    """Create a short-lived JWT access token."""
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "sub": str(user_id),
        "jti": str(uuid.uuid4()),
        "roles": roles,
        "iat": now,
        "exp": now + timedelta(minutes=_settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "type": "access",
    }
    if institution_id:
        payload["institution_id"] = str(institution_id)
    token: str = jwt.encode(payload, _settings.JWT_SECRET_KEY, algorithm=_settings.JWT_ALGORITHM)
    return token


def create_refresh_token(user_id: uuid.UUID) -> str:
    """Create a longer-lived JWT refresh token."""
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "sub": str(user_id),
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(days=_settings.REFRESH_TOKEN_EXPIRE_DAYS),
        "type": "refresh",
    }
    token: str = jwt.encode(payload, _settings.JWT_SECRET_KEY, algorithm=_settings.JWT_ALGORITHM)
    return token


async def consume_refresh_jti(
    redis: "aioredis.Redis",
    jti: str,
    ttl_seconds: int,
) -> bool:
    """Mark a refresh token JTI as used.

    Returns True if the JTI was successfully consumed (first use).
    Returns False if the JTI was already present (replay attack).
    Uses Redis SET NX EX for atomic check-and-set.
    Fails open (returns True) when Redis is unavailable.
    """
    key = f"refresh:used:{jti}"
    try:
        result = await redis.set(key, "1", nx=True, ex=ttl_seconds)
        return result is True
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning("Redis unavailable; skipping refresh JTI replay check for jti=%s", jti)
        return True


async def is_refresh_jti_consumed(
    redis: "aioredis.Redis",
    jti: str,
) -> bool:
    """Return True if the refresh JTI has already been consumed."""
    key = f"refresh:used:{jti}"
    try:
        return bool(await redis.exists(key))
    except Exception:  # noqa: BLE001
        return False


def decode_token(token: str) -> dict[str, object]:
    """Decode and validate a JWT token. Raises on invalid/expired."""
    try:
        payload: dict[str, object] = jwt.decode(
            token,
            _settings.JWT_SECRET_KEY,
            algorithms=[_settings.JWT_ALGORITHM],
        )
        return payload
    except JWTError as e:
        raise UnauthorizedError(f"Invalid token: {e}") from e


def decode_token_no_verify_exp(token: str) -> dict[str, object]:
    """Decode and validate a JWT token without checking expiry.

    Used exclusively for token revocation at logout — a just-expired token
    can still be added to the blocklist so its JTI is blocked for the
    remaining TTL.  Never use this for authentication decisions.
    """
    try:
        payload: dict[str, object] = jwt.decode(
            token,
            _settings.JWT_SECRET_KEY,
            algorithms=[_settings.JWT_ALGORITHM],
            options={"verify_exp": False},
        )
        return payload
    except JWTError as e:
        raise UnauthorizedError(f"Invalid token: {e}") from e


async def register_user(
    db: AsyncSession,
    data: RegisterRequest,
    *,
    commit: bool = True,
) -> AppUser:
    """Register a new user with STUDENT role and student profile.

    When ``commit=False`` the caller is responsible for committing (or rolling
    back) the transaction.  All objects are flushed so their PKs are populated
    and they are queryable within the same transaction before the outer commit.
    Use this when registration is a step inside a larger atomic operation (e.g.
    group-key redemption) so that a later failure rolls back the new user too.
    """
    # Check for duplicate email
    result = await db.execute(select(AppUser).where(AppUser.email == data.email))
    existing = result.scalar_one_or_none()
    if existing is not None:
        raise ConflictError("A user with this email already exists")

    # Create app_user
    user = AppUser(
        email=data.email,
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        account_status=AccountStatus.ACTIVE,
    )
    db.add(user)
    await db.flush()

    # Create user_role (default: STUDENT)
    role = UserRole(
        user_id=user.id,
        role_code=UserRoleCode.STUDENT,
    )
    db.add(role)

    # Create student_profile
    profile = StudentProfile(
        user_id=user.id,
        profile_status=ProfileStatus.ACTIVE,
    )
    db.add(profile)
    await db.flush()

    # Initialize credit wallet (P5.1)
    from app.services.credit import initialize_wallet

    await initialize_wallet(db, profile.id)

    if commit:
        await db.commit()
        await db.refresh(user)
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> AppUser:
    """Authenticate a user by email/password. Returns the user or raises."""
    result = await db.execute(select(AppUser).where(AppUser.email == email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")
    if user.account_status != AccountStatus.ACTIVE:
        raise UnauthorizedError("Account is not active")
    # Update last_login_at — best-effort: a transient commit failure must
    # never prevent a user with valid credentials from logging in.
    try:
        user.last_login_at = datetime.now(UTC)
        await db.commit()
    except Exception:
        await db.rollback()
        logger.warning("Failed to update last_login_at for user %s", user.id)
    return user


async def _get_user_roles(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    """Get active role codes for a user."""
    result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.revoked_at.is_(None),
        )
    )
    roles = result.scalars().all()
    return [r.role_code.value for r in roles]


async def _resolve_institution_id(db: AsyncSession, user_id: uuid.UUID) -> uuid.UUID | None:
    """Return the most recent active institution_id for a user (student or trainer)."""
    from app.models.enums import MembershipStatus
    from app.models.identity import StudentProfile, TrainerProfile
    from app.models.institution import StudentInstitutionMembership, TrainerScopeGrant

    sp_result = await db.execute(select(StudentProfile).where(StudentProfile.user_id == user_id))
    sp = sp_result.scalar_one_or_none()
    if sp is not None:
        sim_result = await db.execute(
            select(StudentInstitutionMembership)
            .where(
                StudentInstitutionMembership.student_profile_id == sp.id,
                StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
            )
            .order_by(StudentInstitutionMembership.starts_at.desc())
            .limit(1)
        )
        sim = sim_result.scalar_one_or_none()
        if sim is not None:
            return sim.institution_id

    tp_result = await db.execute(select(TrainerProfile).where(TrainerProfile.user_id == user_id))
    tp = tp_result.scalar_one_or_none()
    if tp is not None:
        tsg_result = await db.execute(
            select(TrainerScopeGrant)
            .where(
                TrainerScopeGrant.trainer_profile_id == tp.id,
                TrainerScopeGrant.institution_id.is_not(None),
                TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            )
            .order_by(TrainerScopeGrant.created_at.desc())
            .limit(1)
        )
        tsg = tsg_result.scalar_one_or_none()
        if tsg is not None:
            return tsg.institution_id

    return None


async def refresh_access_token(db: AsyncSession, refresh_token: str) -> TokenResponse:
    """Validate a refresh token and issue new access + refresh tokens."""
    payload = decode_token(refresh_token)
    if payload.get("type") != "refresh":
        raise UnauthorizedError("Invalid token type")

    user_id_str = payload.get("sub")
    if not isinstance(user_id_str, str):
        raise UnauthorizedError("Invalid token payload")

    user_id = uuid.UUID(user_id_str)
    result = await db.execute(select(AppUser).where(AppUser.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError("User not found")
    if user.account_status != AccountStatus.ACTIVE:
        raise UnauthorizedError("Account is not active")

    roles = await _get_user_roles(db, user.id)
    institution_id: uuid.UUID | None = await _resolve_institution_id(db, user.id)

    return TokenResponse(access_token=create_access_token(user.id, roles, institution_id=institution_id))
