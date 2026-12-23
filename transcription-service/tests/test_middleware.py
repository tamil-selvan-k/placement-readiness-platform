from __future__ import annotations

import os
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.dependencies import get_config, get_model_manager, get_transcription_service
from app.protocol import PartialTranscriptEvent, SegmentResult, TranscriptionResult
from app.transcriber import TranscriptionService

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator


def _make_mock_service() -> MagicMock:
    mock = MagicMock(spec=TranscriptionService)
    result = TranscriptionResult(
        text="ok",
        language="en",
        duration=1.0,
        segments=[SegmentResult(id=0, start=0.0, end=1.0, text="ok")],
    )
    mock.transcribe_audio.return_value = result
    mock.transcribe_audio_async = AsyncMock(return_value=result)
    mock.active_inferences = 0
    mock.queued_inferences = 0
    return mock


@pytest.fixture
async def authed_app() -> AsyncGenerator[AsyncClient]:
    """App with auth token configured (HTTP AsyncClient)."""
    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()

    os.environ["TRANSCRIPTION_SERVICE_AUTH_TOKEN"] = "my-secret"
    try:
        get_config.cache_clear()
        from app.main import create_app

        app = create_app()
        app.dependency_overrides[get_transcription_service] = _make_mock_service

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac

        app.dependency_overrides.clear()
    finally:
        del os.environ["TRANSCRIPTION_SERVICE_AUTH_TOKEN"]
        get_config.cache_clear()
        get_model_manager.cache_clear()
        get_transcription_service.cache_clear()


@pytest.fixture
def authed_sync_app() -> Generator[TestClient]:
    """App with auth token configured (synchronous TestClient for WS tests)."""
    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()

    os.environ["TRANSCRIPTION_SERVICE_AUTH_TOKEN"] = "my-secret"
    try:
        get_config.cache_clear()
        from app.main import create_app

        app = create_app()
        mock_service = _make_mock_service()
        mock_service.transcribe_stream = MagicMock(
            return_value=[PartialTranscriptEvent(text="ok", is_final=True, segment_id=0)]
        )
        with patch(
            "app.routers.ws.get_transcription_service", return_value=mock_service
        ):
            yield TestClient(app)
    finally:
        del os.environ["TRANSCRIPTION_SERVICE_AUTH_TOKEN"]
        get_config.cache_clear()
        get_model_manager.cache_clear()
        get_transcription_service.cache_clear()


@pytest.fixture
def unauthed_sync_app() -> Generator[TestClient]:
    """App with NO auth token configured (all requests pass through)."""
    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()

    # Ensure the env var is NOT set
    os.environ.pop("TRANSCRIPTION_SERVICE_AUTH_TOKEN", None)
    try:
        get_config.cache_clear()
        from app.main import create_app

        app = create_app()
        mock_service = _make_mock_service()
        with patch(
            "app.routers.ws.get_transcription_service", return_value=mock_service
        ):
            yield TestClient(app)
    finally:
        get_config.cache_clear()
        get_model_manager.cache_clear()
        get_transcription_service.cache_clear()


async def test_no_auth_header_returns_401(authed_app: AsyncClient) -> None:
    response = await authed_app.get("/")
    assert response.status_code == 401
    assert "Missing" in response.json()["detail"]


async def test_wrong_auth_scheme_returns_401(authed_app: AsyncClient) -> None:
    response = await authed_app.get("/", headers={"Authorization": "Basic abc"})
    assert response.status_code == 401


async def test_wrong_token_returns_401(authed_app: AsyncClient) -> None:
    response = await authed_app.get(
        "/", headers={"Authorization": "Bearer wrong-token"}
    )
    assert response.status_code == 401
    assert "Invalid" in response.json()["detail"]


async def test_valid_token_passes(authed_app: AsyncClient) -> None:
    response = await authed_app.get(
        "/", headers={"Authorization": "Bearer my-secret"}
    )
    assert response.status_code == 200


async def test_health_exempt_from_auth(authed_app: AsyncClient) -> None:
    response = await authed_app.get("/health")
    assert response.status_code == 200


async def test_health_ready_exempt_from_auth(authed_app: AsyncClient) -> None:
    response = await authed_app.get("/health/ready")
    # 503 because no model is loaded, but NOT 401
    assert response.status_code == 503


# ---------------------------------------------------------------------------
# New security tests (Bug 1 fix) — 6 tests covering HTTP and WebSocket auth
# ---------------------------------------------------------------------------


async def test_auth_middleware_http_missing_token_returns_401(
    authed_app: AsyncClient,
) -> None:
    """HTTP request with no Authorization header → 401."""
    response = await authed_app.get("/")
    assert response.status_code == 401
    assert "Missing" in response.json()["detail"]


async def test_auth_middleware_http_wrong_token_returns_401(
    authed_app: AsyncClient,
) -> None:
    """HTTP request with wrong Bearer token → 401."""
    response = await authed_app.get("/", headers={"Authorization": "Bearer bad"})
    assert response.status_code == 401
    assert "Invalid" in response.json()["detail"]


async def test_auth_middleware_http_correct_token_passes(
    authed_app: AsyncClient,
) -> None:
    """HTTP request with correct Bearer token → passes through (200)."""
    response = await authed_app.get(
        "/", headers={"Authorization": "Bearer my-secret"}
    )
    assert response.status_code == 200


def test_auth_middleware_ws_missing_token_closes_1008(
    authed_sync_app: TestClient,
) -> None:
    """WebSocket connect with no Authorization header is rejected (close 1008).

    The pure ASGI middleware now handles WebSocket scopes, which the old
    BaseHTTPMiddleware silently skipped.
    """
    with pytest.raises(WebSocketDisconnect) as exc_info, authed_sync_app.websocket_connect(
        "/ws/transcribe"
    ):
        pass  # pragma: no cover
    assert exc_info.value.code == 1008


def test_auth_middleware_ws_correct_token_passes(
    authed_sync_app: TestClient,
) -> None:
    """WebSocket connect with correct Bearer token passes through."""
    with authed_sync_app.websocket_connect(
        "/ws/transcribe",
        headers={"Authorization": "Bearer my-secret"},
    ) as ws:
        ws.send_text("PING")
        data = ws.receive_json()
    assert data["type"] == "pong"


def test_auth_middleware_disabled_when_no_token_configured(
    unauthed_sync_app: TestClient,
) -> None:
    """When service_auth_token is not set, all requests pass through unauthenticated."""
    # HTTP: no auth header → should still return 200 (not 401)
    response = unauthed_sync_app.get("/")
    assert response.status_code == 200

    # WebSocket: no auth header → should connect successfully
    with unauthed_sync_app.websocket_connect("/ws/transcribe") as ws:
        ws.send_text("PING")
        data = ws.receive_json()
    assert data["type"] == "pong"
