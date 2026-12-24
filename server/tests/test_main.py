"""Tests for the main application entry points."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.version import get_platform_version


@pytest.fixture
async def client() -> AsyncClient:  # type: ignore[misc]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def test_root(client: AsyncClient) -> None:
    response = await client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "service" in data


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["version"] == get_platform_version()


async def test_openapi_version_matches_platform_version() -> None:
    assert app.openapi()["info"]["version"] == get_platform_version()


async def test_security_headers_present(client: AsyncClient) -> None:
    """Key security headers must be on every response."""
    response = await client.get("/health")
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"
    assert "frame-ancestors" in response.headers.get("content-security-policy", "")
