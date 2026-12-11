from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.dependencies import get_config, get_model_manager, get_transcription_service
from app.protocol import SegmentResult, TranscriptionResult
from app.transcriber import TranscriptionService

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


def _mock_transcription_result(
    text: str = "hello world",
    language: str = "en",
) -> TranscriptionResult:
    return TranscriptionResult(
        text=text,
        language=language,
        duration=1.5,
        segments=[
            SegmentResult(id=0, start=0.0, end=1.5, text=text),
        ],
    )


@pytest.fixture
def mock_transcription_service() -> MagicMock:
    mock = MagicMock(spec=TranscriptionService)
    result = _mock_transcription_result()
    mock.transcribe_audio.return_value = result
    mock.transcribe_audio_async = AsyncMock(return_value=result)
    mock.active_inferences = 0
    mock.queued_inferences = 0
    return mock


@pytest.fixture
async def client(mock_transcription_service: MagicMock) -> AsyncGenerator[AsyncClient]:
    from app.main import create_app

    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()

    app = create_app()
    app.dependency_overrides[get_transcription_service] = lambda: mock_transcription_service

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac

    app.dependency_overrides.clear()
    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()


@pytest.fixture
def app_for_ws(mock_transcription_service: MagicMock):  # type: ignore[no-untyped-def]
    from app.main import create_app

    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()

    app = create_app()

    with patch("app.routers.ws.get_transcription_service", return_value=mock_transcription_service):
        yield app

    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()
