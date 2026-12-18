"""Pytest configuration and session-level fixtures.

Default run (no flags): all @pytest.mark.integration tests are skipped.

  python -m pytest tests/

Integration run (auto-starts services, creates a test user, injects token):

  python -m pytest tests/ --integration

Override service URLs or reuse existing credentials:

  TEST_SERVER_URL=http://localhost:8000 \\
  TEST_TS_URL=http://localhost:8001 \\
  TEST_EMAIL=myuser@example.com \\
  TEST_PASSWORD=MyPassword1! \\
  python -m pytest tests/ --integration
"""

from __future__ import annotations

import os

# Ensure ENVIRONMENT=test before any app.* module is imported so that
# config.py's production-only validators are skipped during test collection.
# A real .env or CI env block takes precedence (setdefault only sets if absent).
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET_KEY", "pytest-only-secret-not-for-production-00")

import subprocess
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import httpx
import pytest

if TYPE_CHECKING:
    from collections.abc import Generator

# ---------------------------------------------------------------------------
# Redis pool isolation between tests
# ---------------------------------------------------------------------------
# _get_redis_pool() uses @lru_cache, so it returns the SAME pool across
# tests.  pytest-asyncio creates a new event loop per test function; the
# cached pool is then bound to a closed loop, causing "Future attached to a
# different loop" errors.  Clearing the cache after each test ensures the
# next test always creates a fresh pool on its own loop.

@pytest.fixture(autouse=True)
def _reset_redis_pool() -> Generator[None, None, None]:
    yield
    try:
        from app.dependencies import _get_redis_pool
        _get_redis_pool.cache_clear()
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# CLI option & marker registration
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).parent.parent  # placement-readiness-platform/
_SERVER_DIR = _REPO_ROOT / "server"
_TS_DIR = _REPO_ROOT / "transcription-service"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--integration",
        action="store_true",
        default=False,
        help="Run integration tests requiring live services (Postgres, Redis, transcription-service).",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: mark test as requiring live services. Skip unless --integration is passed.",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    if not config.getoption("--integration"):
        skip = pytest.mark.skip(reason="Pass --integration to run live-service tests")
        for item in items:
            if "integration" in item.keywords:
                item.add_marker(skip)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _is_up(url: str, timeout: float = 2.0) -> bool:
    try:
        httpx.get(url, timeout=timeout).raise_for_status()
        return True
    except Exception:
        return False


def _wait_until_up(url: str, retries: int = 15, interval: float = 1.0) -> bool:
    for _ in range(retries):
        if _is_up(url):
            return True
        time.sleep(interval)
    return False


def _start_service(
    name: str,
    cwd: Path,
    cmd: list[str],
    health_url: str,
) -> subprocess.Popen[bytes] | None:
    """Start a service and wait for it to become healthy. Returns None if already up."""
    if _is_up(health_url):
        print(f"\n[integration] {name} already running at {health_url}")
        return None

    print(f"\n[integration] Starting {name}…")
    venv_python = cwd / ".venv" / "bin" / "python"
    if venv_python.exists():
        cmd = [str(venv_python), "-m"] + cmd[1:]  # replace `uvicorn` with `python -m uvicorn`

    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    if not _wait_until_up(health_url):
        proc.terminate()
        pytest.exit(
            f"[integration] {name} failed to start within 15 s. "
            f"Check that {cwd}/.env is configured and dependencies are installed.",
            returncode=1,
        )

    print(f"[integration] {name} is up.")
    return proc


# ---------------------------------------------------------------------------
# Session fixtures — only active under --integration
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def integration_server_url(request: pytest.FixtureRequest) -> str:
    return os.environ.get("TEST_SERVER_URL", "http://localhost:8000")


@pytest.fixture(scope="session")
def integration_ts_url(request: pytest.FixtureRequest) -> str:
    return os.environ.get("TEST_TS_URL", "http://localhost:8001")


@pytest.fixture(scope="session", autouse=True)
def ensure_services(
    request: pytest.FixtureRequest,
    integration_server_url: str,
    integration_ts_url: str,
) -> Generator[None, None, None]:
    """Check/start both services when --integration is active; stop any we started on teardown."""
    if not request.config.getoption("--integration"):
        yield
        return

    started: list[subprocess.Popen[bytes]] = []

    server_proc = _start_service(
        "server",
        _SERVER_DIR,
        ["uvicorn", "main:app", "--port", "8000"],
        f"{integration_server_url}/health",
    )
    if server_proc:
        started.append(server_proc)

    ts_proc = _start_service(
        "transcription-service",
        _TS_DIR,
        ["uvicorn", "main:app", "--port", "8001"],
        f"{integration_ts_url}/health",
    )
    if ts_proc:
        started.append(ts_proc)

    yield

    for proc in started:
        proc.terminate()
        proc.wait(timeout=5)
    if started:
        print(f"\n[integration] Stopped {len(started)} service(s).")


@pytest.fixture(scope="session")
def live_token(
    request: pytest.FixtureRequest,
    ensure_services: None,
    integration_server_url: str,
) -> str:
    """Register (idempotent) + login a test student; return the access_token.

    Reuse via env vars:
      TEST_EMAIL=...  TEST_PASSWORD=...  pytest --integration
    """
    if not request.config.getoption("--integration"):
        pytest.skip("integration only")

    # Allow reuse of an externally supplied token (e.g. already-logged-in session)
    if token := os.environ.get("WS_TEST_TOKEN", ""):
        return token

    unique_tag = uuid.uuid4().hex[:8]
    email = os.environ.get("TEST_EMAIL", f"integtest_{unique_tag}@test.local")
    password = os.environ.get("TEST_PASSWORD", f"IntTest{unique_tag.upper()}1!")
    display_name = os.environ.get("TEST_DISPLAY_NAME", f"Integration Student {unique_tag}")

    base = integration_server_url
    client = httpx.Client(base_url=base, timeout=10)

    # Register — 409 means the user already exists, that's fine
    reg = client.post("/auth/register", json={
        "email": email,
        "password": password,
        "display_name": display_name,
    })
    if reg.status_code not in (201, 409):
        pytest.exit(
            f"[integration] Registration failed: {reg.status_code} {reg.text}",
            returncode=1,
        )

    # Login
    login = client.post("/auth/login", json={"email": email, "password": password})
    if login.status_code != 200:
        pytest.exit(
            f"[integration] Login failed: {login.status_code} {login.text}",
            returncode=1,
        )

    access_token: str = login.json()["access_token"]
    print(f"\n[integration] Logged in as {email} (token: {access_token[:20]}…)")
    return access_token


@pytest.fixture(scope="session")
def live_attempt_id(
    request: pytest.FixtureRequest,
    live_token: str,
    integration_server_url: str,
) -> str | None:
    """Return a usable attempt_id for WS tests.

    Priority:
      1. WS_TEST_ATTEMPT_ID env var (manual override)
      2. POST /interviews/start with the live_token (self-service, no assignment)

    Returns None if attempt creation fails (WS tests that require it will skip).
    """
    if not request.config.getoption("--integration"):
        pytest.skip("integration only")

    if attempt_id := os.environ.get("WS_TEST_ATTEMPT_ID", ""):
        return attempt_id

    client = httpx.Client(
        base_url=integration_server_url,
        headers={"Authorization": f"Bearer {live_token}"},
        timeout=15,
    )

    resp = client.post("/interviews/start", json={
        "configuration_scope": "GENERAL",
    })

    if resp.status_code == 201:
        attempt_id = str(resp.json()["attempt_id"])
        print(f"[integration] Created attempt {attempt_id}")
        return attempt_id

    # Non-fatal: WS tests that need a live attempt will skip gracefully
    print(
        f"[integration] Could not auto-create attempt "
        f"({resp.status_code}: {resp.text[:200]}). "
        "Set WS_TEST_ATTEMPT_ID manually or provision interview data."
    )
    return None
