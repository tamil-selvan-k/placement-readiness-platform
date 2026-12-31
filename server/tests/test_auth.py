"""Tests for the authentication service: password hashing, JWT tokens, and auth endpoints."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.dependencies import get_current_user, get_optional_user
from app.exceptions import UnauthorizedError
from app.models.enums import AccountStatus, UserRoleCode
from app.services.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

# --- Password hashing tests ---


def test_hash_password_returns_bcrypt_hash() -> None:
    hashed = hash_password("my-secure-password")
    assert hashed.startswith("$2")
    assert len(hashed) > 50


def test_verify_password_correct() -> None:
    plain = "test-password-123"
    hashed = hash_password(plain)
    assert verify_password(plain, hashed) is True


def test_verify_password_incorrect() -> None:
    hashed = hash_password("correct-password")
    assert verify_password("wrong-password", hashed) is False


def test_hash_password_different_each_time() -> None:
    """bcrypt uses random salts, so two hashes of the same password differ."""
    h1 = hash_password("same-password")
    h2 = hash_password("same-password")
    assert h1 != h2
    # But both verify correctly
    assert verify_password("same-password", h1)
    assert verify_password("same-password", h2)


# --- JWT token tests ---


def test_create_and_decode_access_token() -> None:
    user_id = uuid.uuid4()
    roles = ["STUDENT"]
    token = create_access_token(user_id, roles)
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["roles"] == roles
    assert payload["type"] == "access"


def test_create_access_token_with_institution() -> None:
    user_id = uuid.uuid4()
    inst_id = uuid.uuid4()
    token = create_access_token(user_id, ["STUDENT"], institution_id=inst_id)
    payload = decode_token(token)
    assert payload["institution_id"] == str(inst_id)


def test_create_and_decode_refresh_token() -> None:
    user_id = uuid.uuid4()
    token = create_refresh_token(user_id)
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["type"] == "refresh"


def test_decode_expired_token_raises() -> None:
    """An expired token should raise UnauthorizedError."""
    from jose import jwt as jose_jwt

    settings = get_settings()
    payload = {
        "sub": str(uuid.uuid4()),
        "roles": ["STUDENT"],
        "type": "access",
        "iat": datetime.now(UTC) - timedelta(hours=2),
        "exp": datetime.now(UTC) - timedelta(hours=1),
    }
    token = jose_jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

    from app.exceptions import UnauthorizedError

    with pytest.raises(UnauthorizedError):
        decode_token(token)


def test_decode_invalid_token_raises() -> None:
    from app.exceptions import UnauthorizedError

    with pytest.raises(UnauthorizedError):
        decode_token("not-a-valid-token")


def test_decode_wrong_secret_raises() -> None:
    """A token signed with a different secret should fail."""
    from jose import jwt as jose_jwt

    payload = {
        "sub": str(uuid.uuid4()),
        "type": "access",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    token = jose_jwt.encode(payload, "wrong-secret", algorithm="HS256")

    from app.exceptions import UnauthorizedError

    with pytest.raises(UnauthorizedError):
        decode_token(token)


# --- Auth endpoint tests (mocked DB) ---


@pytest.fixture
def mock_db() -> AsyncMock:
    """Create a mock async database session."""
    db = AsyncMock()
    db.commit = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    return db


def _make_mock_user(
    user_id: uuid.UUID | None = None,
    email: str = "test@example.com",
    password: str = "test-password-123",
    status: AccountStatus = AccountStatus.ACTIVE,
) -> MagicMock:
    """Create a mock AppUser."""
    user = MagicMock()
    user.id = user_id or uuid.uuid4()
    user.email = email
    user.password_hash = hash_password(password)
    user.display_name = "Test User"
    user.account_status = status
    user.last_login_at = None
    return user


def _make_mock_role(user_id: uuid.UUID, role: UserRoleCode = UserRoleCode.STUDENT) -> MagicMock:
    """Create a mock UserRole."""
    r = MagicMock()
    r.user_id = user_id
    r.role_code = role
    r.revoked_at = None
    return r


@pytest.mark.asyncio
async def test_get_current_user_fails_closed_when_redis_is_unavailable() -> None:
    """A Redis outage cannot bypass the access-token revocation list."""
    db = AsyncMock()
    redis = AsyncMock()
    redis.exists.side_effect = RuntimeError("Redis unavailable")
    token_payload = {
        "sub": str(uuid.uuid4()),
        "type": "access",
        "jti": "revoked-token",
    }

    with (
        patch("app.services.auth.decode_token", return_value=token_payload),
        pytest.raises(UnauthorizedError, match="Session revocation check is unavailable"),
    ):
        await get_current_user(
            authorization="Bearer token",
            access_token=None,
            db=db,
            redis=redis,
        )

    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_optional_user_fails_closed_when_redis_is_unavailable() -> None:
    """Optional auth must not treat an unverifiable token as an authenticated user."""
    db = AsyncMock()
    redis = AsyncMock()
    redis.exists.side_effect = RuntimeError("Redis unavailable")
    token_payload = {
        "sub": str(uuid.uuid4()),
        "type": "access",
        "jti": "revoked-token",
    }

    with patch("app.services.auth.decode_token", return_value=token_payload):
        user = await get_optional_user(
            authorization="Bearer token",
            access_token=None,
            db=db,
            redis=redis,
        )

    assert user is None
    db.execute.assert_not_awaited()


async def test_register_user_creates_user(mock_db: AsyncMock) -> None:
    """register_user should create user, role, and profile."""
    from app.schemas.auth import RegisterRequest
    from app.services.auth import register_user

    # Mock: no existing user
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    # Need to handle the flush that sets the user.id
    async def fake_flush() -> None:
        pass

    mock_db.flush = AsyncMock(side_effect=fake_flush)

    data = RegisterRequest(
        email="new@example.com",
        password="secure-password-123",
        display_name="New User",
    )

    await register_user(mock_db, data)
    # Verify add was called 5 times (user, role, profile, wallet, initial_grant_txn)
    assert mock_db.add.call_count == 5
    assert mock_db.commit.called


@pytest.mark.asyncio
async def test_register_user_duplicate_email_raises(mock_db: AsyncMock) -> None:
    """register_user should raise ConflictError for duplicate email."""
    from app.exceptions import ConflictError
    from app.schemas.auth import RegisterRequest
    from app.services.auth import register_user

    existing_user = _make_mock_user()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = existing_user
    mock_db.execute = AsyncMock(return_value=mock_result)

    data = RegisterRequest(
        email="existing@example.com",
        password="password-123",
        display_name="Duplicate",
    )

    with pytest.raises(ConflictError):
        await register_user(mock_db, data)


@pytest.mark.asyncio
async def test_authenticate_user_success(mock_db: AsyncMock) -> None:
    """authenticate_user returns user on correct credentials."""
    from app.services.auth import authenticate_user

    password = "correct-password"
    user = _make_mock_user(password=password)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = user
    mock_db.execute = AsyncMock(return_value=mock_result)

    result = await authenticate_user(mock_db, "test@example.com", password)
    assert result.email == "test@example.com"


@pytest.mark.asyncio
async def test_authenticate_user_wrong_password(mock_db: AsyncMock) -> None:
    """authenticate_user raises on wrong password."""
    from app.exceptions import UnauthorizedError
    from app.services.auth import authenticate_user

    user = _make_mock_user(password="correct-password")
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = user
    mock_db.execute = AsyncMock(return_value=mock_result)

    with pytest.raises(UnauthorizedError):
        await authenticate_user(mock_db, "test@example.com", "wrong-password")


@pytest.mark.asyncio
async def test_authenticate_user_not_found(mock_db: AsyncMock) -> None:
    """authenticate_user raises when user not found."""
    from app.exceptions import UnauthorizedError
    from app.services.auth import authenticate_user

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    with pytest.raises(UnauthorizedError):
        await authenticate_user(mock_db, "ghost@example.com", "any-password")


@pytest.mark.asyncio
async def test_authenticate_inactive_user_raises(mock_db: AsyncMock) -> None:
    """authenticate_user raises when account is not ACTIVE."""
    from app.exceptions import UnauthorizedError
    from app.services.auth import authenticate_user

    user = _make_mock_user(password="password", status=AccountStatus.SUSPENDED)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = user
    mock_db.execute = AsyncMock(return_value=mock_result)

    with pytest.raises(UnauthorizedError):
        await authenticate_user(mock_db, "test@example.com", "password")


# --- Auth endpoint integration-style tests ---


@pytest.fixture
async def test_client() -> AsyncClient:  # type: ignore[misc]
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def test_logout_endpoint(test_client: AsyncClient) -> None:
    """POST /auth/logout should return 200."""
    response = await test_client.post("/auth/logout")
    assert response.status_code == 200
    assert response.json()["message"] == "Logged out successfully"


# --- Full auth flow integration test (Gap 6) ---


@pytest.mark.asyncio
async def test_full_auth_flow() -> None:
    """Integration-style test covering the entire auth lifecycle:
    1. Register a new user
    2. Login with those credentials
    3. Access a protected endpoint using the access token
    4. Refresh the token
    5. Logout (revoke refresh token)
    6. Confirm the refresh token no longer works

    We mock the DB dependency so the flow exercises the full HTTP layer,
    middleware, routers, and service functions without a live database.
    """
    from app.dependencies import get_db
    from app.main import app

    test_email = "flow-test@example.com"
    test_password = "integration-test-123"
    test_display_name = "Flow Test User"

    stored_user_id = uuid.uuid4()
    stored_password_hash = hash_password(test_password)

    def _build_user() -> MagicMock:
        u = MagicMock()
        u.id = stored_user_id
        u.email = test_email
        u.password_hash = stored_password_hash
        u.display_name = test_display_name
        u.account_status = AccountStatus.ACTIVE
        u.last_login_at = None
        return u

    def _build_role() -> MagicMock:
        r = MagicMock()
        r.user_id = stored_user_id
        r.role_code = UserRoleCode.STUDENT
        r.revoked_at = None
        return r

    # Track which request we're serving (each HTTP request gets its own db)
    request_index = 0

    async def _mock_get_db():  # type: ignore[no-untyped-def]
        nonlocal request_index
        current_request = request_index
        request_index += 1

        db = AsyncMock()
        db.commit = AsyncMock()
        db.flush = AsyncMock()
        db.add = MagicMock()

        mock_user = _build_user()

        async def _fake_refresh(obj: object) -> None:
            """Simulate db.refresh by patching the ORM object with stored values."""
            obj.id = mock_user.id  # type: ignore[attr-defined]
            obj.email = mock_user.email  # type: ignore[attr-defined]
            obj.display_name = mock_user.display_name  # type: ignore[attr-defined]
            obj.account_status = mock_user.account_status  # type: ignore[attr-defined]

        db.refresh = AsyncMock(side_effect=_fake_refresh)

        no_user_result = MagicMock()
        no_user_result.scalar_one_or_none.return_value = None

        user_found_result = MagicMock()
        user_found_result.scalar_one_or_none.return_value = mock_user

        def _roles_result() -> MagicMock:
            r = MagicMock()
            r.scalars.return_value.all.return_value = [_build_role()]
            return r

        if current_request == 0:
            # Register: execute(check email dup) -> execute(wallet existence check) ->
            #           execute(get credit policy) -> execute(get roles)
            db.execute = AsyncMock(side_effect=[no_user_result, no_user_result, no_user_result, _roles_result()])
        elif current_request == 1:
            # Login: execute(find user by email) -> execute(get roles)
            # -> execute(StudentProfile for institution_id) -> execute(TrainerProfile fallback)
            db.execute = AsyncMock(side_effect=[user_found_result, _roles_result(), no_user_result, no_user_result])
        elif current_request == 2:
            # Refresh: execute(find user by id) -> execute(get roles)
            # -> execute(StudentProfile for institution_id) -> execute(TrainerProfile fallback)
            db.execute = AsyncMock(side_effect=[user_found_result, _roles_result(), no_user_result, no_user_result])
        else:
            db.execute = AsyncMock(return_value=no_user_result)

        yield db

    app.dependency_overrides[get_db] = _mock_get_db

    # Mock Redis so the refresh endpoint can consume JTI without a live Redis.
    from app.dependencies import get_redis

    mock_redis = AsyncMock()
    # SET NX EX returns True (token not yet consumed) for the first call,
    # then None to simulate the token already being consumed on subsequent uses.
    mock_redis.set = AsyncMock(side_effect=[True, None])

    async def _mock_get_redis() -> AsyncMock:
        return mock_redis

    app.dependency_overrides[get_redis] = _mock_get_redis

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. Register
            resp = await client.post(
                "/auth/register",
                json={
                    "email": test_email,
                    "password": test_password,
                    "display_name": test_display_name,
                },
            )
            assert resp.status_code == 201, f"Register failed: {resp.text}"
            reg_data = resp.json()
            assert reg_data["email"] == test_email

            # 2. Login
            resp = await client.post(
                "/auth/login",
                json={"email": test_email, "password": test_password},
            )
            assert resp.status_code == 200, f"Login failed: {resp.text}"
            tokens = resp.json()
            assert "access_token" in tokens
            # refresh_token must NOT be in the response body — it's in an HTTP-only cookie
            assert "refresh_token" not in tokens
            access_token = tokens["access_token"]

            # Verify the refresh_token cookie was set as HTTP-only
            login_cookies = resp.cookies
            assert "refresh_token" in login_cookies, "refresh_token must be set as cookie"

            # 3. Access a protected endpoint: verify the token is valid
            payload = decode_token(access_token)
            assert payload["sub"] == str(stored_user_id)
            assert payload["type"] == "access"
            assert "STUDENT" in payload["roles"]  # type: ignore[operator]

            # Verify the X-Request-Id header is present (middleware working)
            resp = await client.get("/")
            assert resp.status_code == 200
            assert "x-request-id" in resp.headers

            # 4. Refresh the token using the cookie (httpx AsyncClient forwards cookies automatically)
            resp = await client.post("/auth/refresh")
            assert resp.status_code == 200, f"Refresh failed: {resp.text}"
            new_tokens = resp.json()
            assert "access_token" in new_tokens
            assert "refresh_token" not in new_tokens
            # Verify the new access token is valid and contains the right claims
            new_payload = decode_token(new_tokens["access_token"])
            assert new_payload["sub"] == str(stored_user_id)
            assert new_payload["type"] == "access"

            # 5. Logout
            resp = await client.post("/auth/logout")
            assert resp.status_code == 200
            assert resp.json()["message"] == "Logged out successfully"

            # 6. Confirm refresh with no cookie fails (cookies cleared by logout)
            resp = await client.post("/auth/refresh")
            assert resp.status_code == 401
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_redis, None)


# --- Role enforcement test (Gap 7.1) ---


@pytest.mark.asyncio
async def test_student_cannot_access_admin_endpoint() -> None:
    """A student token should be rejected by an admin-only endpoint (403)."""
    from fastapi import APIRouter, Depends

    from app.dependencies import get_db, get_redis, require_role
    from app.main import app

    # Create a temporary admin-only router
    _test_router = APIRouter()

    @_test_router.get("/test-admin-only")
    async def _admin_only(
        _user: object = Depends(require_role("ADMIN")),
    ) -> dict[str, str]:
        return {"access": "granted"}

    app.include_router(_test_router)

    student_user_id = uuid.uuid4()

    async def _mock_get_db():  # type: ignore[no-untyped-def]
        db = AsyncMock()
        # get_current_user: returns a valid user
        user_result = MagicMock()
        user = MagicMock()
        user.id = student_user_id
        user.email = "student@example.com"
        user.account_status = AccountStatus.ACTIVE
        user_result.scalar_one_or_none.return_value = user

        # require_role check: returns roles with only STUDENT
        role = MagicMock()
        role.role_code = UserRoleCode.STUDENT
        role.revoked_at = None
        roles_result = MagicMock()
        roles_result.scalars.return_value.all.return_value = [role]

        db.execute = AsyncMock(side_effect=[user_result, roles_result])
        yield db

    mock_redis = AsyncMock()
    mock_redis.exists = AsyncMock(return_value=0)  # JTI not revoked

    async def _mock_get_redis() -> AsyncMock:
        return mock_redis

    app.dependency_overrides[get_db] = _mock_get_db
    app.dependency_overrides[get_redis] = _mock_get_redis

    try:
        # Create a valid access token for the student
        token = create_access_token(student_user_id, ["STUDENT"])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get(
                "/test-admin-only",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    finally:
        app.dependency_overrides.clear()
        # Clean up the test route
        app.routes[:] = [r for r in app.routes if getattr(r, "path", None) != "/test-admin-only"]


# ---------------------------------------------------------------------------
# Cookie-based authentication tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_access_token_cookie_set_on_login() -> None:
    """Login must set both access_token and refresh_token as HTTP-only cookies."""
    import uuid
    from unittest.mock import AsyncMock, MagicMock

    from httpx import ASGITransport, AsyncClient

    from app.dependencies import get_db
    from app.main import app
    from app.models.enums import AccountStatus, UserRoleCode
    from app.services.auth import hash_password

    user_id = uuid.uuid4()
    password = "SecurePass123"
    password_hash = hash_password(password)

    mock_user = MagicMock()
    mock_user.id = user_id
    mock_user.email = "cookietest@example.com"
    mock_user.password_hash = password_hash
    mock_user.account_status = AccountStatus.ACTIVE
    mock_user.last_login_at = None

    mock_role = MagicMock()
    mock_role.role_code = UserRoleCode.STUDENT
    mock_role.revoked_at = None

    async def _mock_get_db():  # type: ignore[no-untyped-def]
        db = AsyncMock()
        db.commit = AsyncMock()
        user_result = MagicMock()
        user_result.scalar_one_or_none.return_value = mock_user
        roles_result = MagicMock()
        roles_result.scalars.return_value.all.return_value = [mock_role]
        no_result = MagicMock()
        no_result.scalar_one_or_none.return_value = None
        # Login: find user -> get roles -> StudentProfile (institution_id) -> TrainerProfile fallback
        db.execute = AsyncMock(side_effect=[user_result, roles_result, no_result, no_result])
        yield db

    app.dependency_overrides[get_db] = _mock_get_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/auth/login",
                json={"email": "cookietest@example.com", "password": password},
            )
        assert resp.status_code == 200
        # access_token in body
        assert "access_token" in resp.json()
        # refresh_token NOT in body
        assert "refresh_token" not in resp.json()
        # Both cookies must be set
        assert "access_token" in resp.cookies, "access_token cookie missing"
        assert "refresh_token" in resp.cookies, "refresh_token cookie missing"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_cookie_auth_works_without_bearer_header() -> None:
    """get_current_user must accept the access_token cookie without an Authorization header."""
    import uuid
    from unittest.mock import AsyncMock, MagicMock

    from fastapi import APIRouter, Depends
    from httpx import ASGITransport, AsyncClient

    from app.dependencies import get_current_user, get_db, get_redis
    from app.main import app
    from app.models.enums import AccountStatus
    from app.services.auth import create_access_token

    user_id = uuid.uuid4()
    mock_user = MagicMock()
    mock_user.id = user_id
    mock_user.account_status = AccountStatus.ACTIVE

    _cookie_router = APIRouter()

    @_cookie_router.get("/test-cookie-auth")
    async def _cookie_protected(user: MagicMock = Depends(get_current_user)) -> dict[str, str]:
        return {"user_id": str(user.id)}

    app.include_router(_cookie_router)

    async def _mock_get_db():  # type: ignore[no-untyped-def]
        db = AsyncMock()
        user_result = MagicMock()
        user_result.scalar_one_or_none.return_value = mock_user
        db.execute = AsyncMock(return_value=user_result)
        yield db

    mock_redis = AsyncMock()
    mock_redis.exists = AsyncMock(return_value=0)  # JTI not revoked

    async def _mock_get_redis() -> AsyncMock:
        return mock_redis

    app.dependency_overrides[get_db] = _mock_get_db
    app.dependency_overrides[get_redis] = _mock_get_redis

    try:
        token = create_access_token(user_id, ["STUDENT"])

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Send token as cookie only — no Authorization header
            client.cookies.set("access_token", token)
            resp = await client.get("/test-cookie-auth")
        assert resp.status_code == 200, f"Cookie auth failed: {resp.text}"
        assert resp.json()["user_id"] == str(user_id)
    finally:
        app.dependency_overrides.clear()
        app.routes[:] = [r for r in app.routes if getattr(r, "path", None) != "/test-cookie-auth"]


# ---------------------------------------------------------------------------
# get_optional_user Redis-unavailable behavior
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_optional_user_fails_closed_integration() -> None:
    """Integration: get_optional_user returns anonymous through the full app stack when Redis is down.

    Complements the unit test above. Exercises the full FastAPI dependency chain
    to confirm fail-closed behaviour survives DI wiring and middleware.
    """
    from unittest.mock import AsyncMock, MagicMock

    from fastapi import APIRouter, Depends
    from httpx import ASGITransport, AsyncClient

    from app.dependencies import get_db, get_optional_user, get_redis
    from app.main import app
    from app.models.enums import AccountStatus
    from app.services.auth import create_access_token

    user_id = uuid.uuid4()
    mock_user = MagicMock()
    mock_user.id = user_id
    mock_user.account_status = AccountStatus.ACTIVE

    # Wire a temporary route that returns the optional user (or None)
    _optional_router = APIRouter()

    @_optional_router.get("/test-optional-auth")
    async def _optional_route(
        user: object = Depends(get_optional_user),
    ) -> dict[str, str]:
        user_id = getattr(user, "id", None)
        return {"user_id": str(user_id) if user_id is not None else "anonymous"}

    app.include_router(_optional_router)

    async def _mock_get_db():  # type: ignore[no-untyped-def]
        db = AsyncMock()
        user_result = MagicMock()
        user_result.scalar_one_or_none.return_value = mock_user
        db.execute = AsyncMock(return_value=user_result)
        yield db

    # Redis raises on every call — simulates total cache unavailability
    broken_redis = AsyncMock()
    broken_redis.exists = AsyncMock(side_effect=ConnectionError("Redis is down"))

    async def _mock_get_redis() -> AsyncMock:
        return broken_redis

    app.dependency_overrides[get_db] = _mock_get_db
    app.dependency_overrides[get_redis] = _mock_get_redis

    try:
        # Create a valid (not revoked) access token that DOES have a JTI so the
        # revocation path is exercised (tokens without JTI skip the check entirely).
        token = create_access_token(user_id, ["STUDENT"])

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            client.cookies.set("access_token", token)
            resp = await client.get("/test-optional-auth")

        assert resp.status_code == 200, f"Route failed: {resp.text}"
        # Fails closed: when Redis is unavailable, the user must be treated as
        # anonymous (None) rather than allowing a potentially revoked token through.
        assert resp.json()["user_id"] == "anonymous", (
            "get_optional_user must return None (fail closed) when Redis is unavailable"
        )
    finally:
        app.dependency_overrides.clear()
        app.routes[:] = [
            r for r in app.routes if getattr(r, "path", None) != "/test-optional-auth"
        ]
