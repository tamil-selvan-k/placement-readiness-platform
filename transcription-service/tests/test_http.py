from __future__ import annotations

import io
import struct
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.dependencies import get_config, get_model_manager, get_transcription_service
from app.protocol import SegmentResult, TranscriptionResult
from app.transcriber import InferenceCapacityError, TranscriptionService

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


async def test_root(client: AsyncClient) -> None:
    response = await client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "transcription-service"
    assert "whisper" in data["engine"]


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "ready" in data
    assert "model_loaded" in data
    assert "active_inferences" in data
    assert "queued_inferences" in data


async def test_transcribe_returns_result(
    client: AsyncClient, mock_transcription_service: MagicMock
) -> None:
    wav_bytes = _make_wav_bytes()
    response = await client.post(
        "/transcribe",
        files={"file": ("test.wav", wav_bytes, "audio/wav")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["text"] == "hello world"
    assert data["language"] == "en"
    assert len(data["segments"]) == 1
    mock_transcription_service.transcribe_audio_async.assert_called_once()


async def test_transcribe_rejects_oversized_upload_before_inference(
    client: AsyncClient,
) -> None:
    """The upload read is capped at max bytes plus one before inference."""
    config = MagicMock()
    config.ws_max_audio_bytes = 8
    with patch("app.routers.http.get_config", return_value=config):
        response = await client.post(
            "/transcribe",
            files={"file": ("large.wav", b"x" * 32, "audio/wav")},
        )
    assert response.status_code == 413


async def test_transcribe_empty_file(client: AsyncClient) -> None:
    response = await client.post(
        "/transcribe",
        files={"file": ("test.wav", b"", "audio/wav")},
    )
    assert response.status_code == 400
    assert "Empty" in response.json()["detail"]


async def test_transcribe_with_language(
    client: AsyncClient, mock_transcription_service: MagicMock
) -> None:
    wav_bytes = _make_wav_bytes()
    response = await client.post(
        "/transcribe",
        files={"file": ("test.wav", wav_bytes, "audio/wav")},
        data={"language": "fr"},
    )
    assert response.status_code == 200
    call_args = mock_transcription_service.transcribe_audio_async.call_args
    request = call_args[0][1]
    assert request.language == "fr"


async def test_transcribe_service_error(
    client: AsyncClient, mock_transcription_service: MagicMock
) -> None:
    mock_transcription_service.transcribe_audio_async.side_effect = RuntimeError("model crash")
    wav_bytes = _make_wav_bytes()
    response = await client.post(
        "/transcribe",
        files={"file": ("test.wav", wav_bytes, "audio/wav")},
    )
    assert response.status_code == 500
    assert "Transcription failed" in response.json()["detail"]


def _make_wav_bytes(duration: float = 0.05, sample_rate: int = 16000) -> bytes:
    n_samples = int(sample_rate * duration)
    t = np.linspace(0, duration, n_samples, endpoint=False)
    raw = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
    buf = io.BytesIO()
    data_size = n_samples * 2
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_size))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack("<IHHIIHH", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16))
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    buf.write(raw.tobytes())
    return buf.getvalue()


# --- P0-1: Audio format validation tests ---


async def test_transcribe_unsupported_format(client: AsyncClient) -> None:
    """Uploading data with no recognised magic bytes and 'raw' excluded → 400.

    After the Bug-2 fix, unrecognised binary data is accepted as raw PCM when
    'raw' is in the config's accepted_formats (the default).  To test the
    rejection path we patch the router's config view to exclude 'raw'.
    """
    mock_config = MagicMock()
    mock_config.audio_accepted_formats = ["wav", "webm", "ogg", "mp3", "flac"]
    mock_config.model_id = "large-v3"
    mock_config.ws_max_audio_bytes = 50 * 1024 * 1024
    with patch("app.routers.http.get_config", return_value=mock_config):
        response = await client.post(
            "/transcribe",
            files={
                "file": ("test.bin", b"\x00\x00\x00\x00\x00\x00", "application/octet-stream")
            },
        )
    assert response.status_code == 400
    assert "Unsupported" in response.json()["detail"] or "too short" in response.json()["detail"]


async def test_transcribe_too_short_audio(client: AsyncClient) -> None:
    """Uploading data too short to identify returns 400."""
    response = await client.post(
        "/transcribe",
        files={"file": ("test.bin", b"\x01\x02", "application/octet-stream")},
    )
    assert response.status_code == 400


# --- P0-3: Service auth tests ---


@pytest.fixture
async def authed_client() -> AsyncGenerator[AsyncClient]:
    """Client configured with auth token."""
    import os

    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()

    # Set auth token via env
    os.environ["TRANSCRIPTION_SERVICE_AUTH_TOKEN"] = "test-secret-token"
    try:
        get_config.cache_clear()
        from app.main import create_app

        mock_svc = MagicMock(spec=TranscriptionService)
        result = TranscriptionResult(
            text="hello",
            language="en",
            duration=1.0,
            segments=[SegmentResult(id=0, start=0.0, end=1.0, text="hello")],
        )
        mock_svc.transcribe_audio.return_value = result
        mock_svc.transcribe_audio_async = AsyncMock(return_value=result)
        mock_svc.active_inferences = 0
        mock_svc.queued_inferences = 0

        app = create_app()
        app.dependency_overrides[get_transcription_service] = lambda: mock_svc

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


async def test_auth_required_no_token(authed_client: AsyncClient) -> None:
    """Request without token returns 401 when auth is configured."""
    response = await authed_client.get("/")
    assert response.status_code == 401


async def test_auth_required_wrong_token(authed_client: AsyncClient) -> None:
    """Request with wrong token returns 401."""
    response = await authed_client.get(
        "/", headers={"Authorization": "Bearer wrong-token"}
    )
    assert response.status_code == 401


async def test_auth_valid_token(authed_client: AsyncClient) -> None:
    """Request with valid token succeeds."""
    response = await authed_client.get(
        "/", headers={"Authorization": "Bearer test-secret-token"}
    )
    assert response.status_code == 200


async def test_auth_health_exempt(authed_client: AsyncClient) -> None:
    """Health endpoint is exempt from auth."""
    response = await authed_client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


# --- P1-2: Backpressure / 503 tests ---


async def test_transcribe_503_on_capacity(
    client: AsyncClient, mock_transcription_service: MagicMock
) -> None:
    """When inference queue is full, return 503."""
    mock_transcription_service.transcribe_audio_async.side_effect = InferenceCapacityError(
        "Inference queue is full"
    )
    wav_bytes = _make_wav_bytes()
    response = await client.post(
        "/transcribe",
        files={"file": ("test.wav", wav_bytes, "audio/wav")},
    )
    assert response.status_code == 503
    assert "queue is full" in response.json()["detail"]


# --- P2-1: Health readiness endpoint tests ---


async def test_health_ready_not_loaded(client: AsyncClient) -> None:
    """Readiness probe returns 503 when no model is loaded."""
    response = await client.get("/health/ready")
    assert response.status_code == 503


async def test_health_returns_inference_counts(client: AsyncClient) -> None:
    """Health endpoint returns active and queued inference counts."""
    response = await client.get("/health")
    data = response.json()
    assert data["active_inferences"] == 0
    assert data["queued_inferences"] == 0
