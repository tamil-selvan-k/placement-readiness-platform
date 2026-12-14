"""Authentication service: password hashing, JWT tokens, user registration/login."""

import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.exceptions import ConflictError, UnauthorizedError
from app.models.enums import AccountStatus, ProfileStatus, UserRoleCode
from app.models.identity import AppUser, StudentProfile, UserRole
from app.schemas.auth import RegisterRequest, TokenResponse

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
    now = datetime.now(timezone.utc)
    payload: dict[str, object] = {
        "sub": str(user_id),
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
    now = datetime.now(timezone.utc)
    payload: dict[str, object] = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(days=_settings.REFRESH_TOKEN_EXPIRE_DAYS),
        "type": "refresh",
    }
    token: str = jwt.encode(payload, _settings.JWT_SECRET_KEY, algorithm=_settings.JWT_ALGORITHM)
    return token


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


async def register_user(db: AsyncSession, data: RegisterRequest) -> AppUser:
    """Register a new user with STUDENT role and student profile."""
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
    # Update last_login_at
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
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

    return TokenResponse(
        access_token=create_access_token(user.id, roles),
        refresh_token=create_refresh_token(user.id),
    )
