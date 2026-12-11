from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.dependencies import get_config, get_model_manager, get_transcription_service
from app.protocol import SegmentResult, TranscriptionResult
from app.transcriber import TranscriptionService

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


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
    """App with auth token configured."""
    import os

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
