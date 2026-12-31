from __future__ import annotations

import io
import struct
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from starlette.testclient import TestClient

from app.dependencies import get_config, get_model_manager, get_transcription_service
from app.protocol import PartialTranscriptEvent, SegmentResult, TranscriptionResult
from app.transcriber import InferenceCapacityError, TranscriptionService

if TYPE_CHECKING:
    from collections.abc import Generator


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


def _mock_result(text: str = "hello world") -> TranscriptionResult:
    return TranscriptionResult(
        text=text,
        language="en",
        duration=1.0,
        segments=[SegmentResult(id=0, start=0.0, end=1.0, text=text)],
    )


@pytest.fixture
def ws_service() -> MagicMock:
    mock = MagicMock(spec=TranscriptionService)
    result = _mock_result()
    mock.transcribe_audio.return_value = result
    mock.transcribe_audio_async = AsyncMock(return_value=result)
    mock.transcribe_stream.return_value = [
        PartialTranscriptEvent(text="hello world", is_final=True, segment_id=0),
    ]
    mock.active_inferences = 0
    mock.queued_inferences = 0
    return mock


@pytest.fixture
def ws_client(ws_service: MagicMock) -> Generator[TestClient, None, None]:
    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()

    from app.main import create_app

    app = create_app()

    with patch(
        "app.routers.ws.get_transcription_service", return_value=ws_service
    ):
        yield TestClient(app)

    get_config.cache_clear()
    get_model_manager.cache_clear()
    get_transcription_service.cache_clear()


def test_ws_end_transcription(ws_client: TestClient, ws_service: MagicMock) -> None:
    wav_data = _make_wav_bytes()
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(wav_data)
        ws.send_text("END")
        data = ws.receive_json()
        assert data["type"] == "transcription"
        assert data["text"] == "hello world"
        assert data["language"] == "en"
        assert len(data["segments"]) == 1
    ws_service.transcribe_audio_async.assert_called_once()


def test_ws_end_no_audio(ws_client: TestClient) -> None:
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text("END")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "no audio" in data["detail"]


def test_ws_reset(ws_client: TestClient, ws_service: MagicMock) -> None:
    wav_data = _make_wav_bytes()
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(wav_data)
        ws.send_text("RESET")
        data = ws.receive_json()
        assert data["type"] == "reset"

        ws.send_text("END")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "no audio" in data["detail"]
    ws_service.transcribe_audio_async.assert_not_called()


def test_ws_ping(ws_client: TestClient) -> None:
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text("PING")
        data = ws.receive_json()
        assert data["type"] == "pong"


def test_ws_config_update(ws_client: TestClient) -> None:
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text('{"language": "fr", "temperature": 0.5}')
        data = ws.receive_json()
        assert data["type"] == "config_updated"
        assert data["config"]["language"] == "fr"
        assert data["config"]["temperature"] == 0.5


def test_ws_invalid_config(ws_client: TestClient) -> None:
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text("{invalid json")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "invalid config" in data["detail"]


def test_ws_multiple_transcriptions(
    ws_client: TestClient, ws_service: MagicMock
) -> None:
    ws_service.transcribe_audio_async = AsyncMock(
        side_effect=[_mock_result("first"), _mock_result("second")]
    )
    wav_data = _make_wav_bytes()
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(wav_data)
        ws.send_text("END")
        data1 = ws.receive_json()
        assert data1["text"] == "first"

        ws.send_bytes(wav_data)
        ws.send_text("END")
        data2 = ws.receive_json()
        assert data2["text"] == "second"
    assert ws_service.transcribe_audio_async.call_count == 2


# --- P0-1: WS audio validation tests ---


def test_ws_end_unsupported_format(ws_client: TestClient) -> None:
    """Unknown magic bytes return error on END when 'raw' is not in accepted formats."""
    # Patch ws.get_config so that 'raw' is NOT in accepted_formats; without
    # this, unrecognised binary data would be treated as raw PCM (Bug 2 fix).
    mock_config = MagicMock()
    mock_config.audio_accepted_formats = ["wav", "webm", "ogg", "mp3", "flac"]
    mock_config.ws_max_audio_bytes = 50 * 1024 * 1024
    mock_config.ws_idle_timeout_seconds = 300.0
    mock_config.model_id = "large-v3"
    with patch("app.routers.ws.get_config", return_value=mock_config), ws_client.websocket_connect(
        "/ws/transcribe"
    ) as ws:
        ws.send_bytes(b"\x00\x00\x00\x00\x00\x00\x00\x00")
        ws.send_text("END")
        data = ws.receive_json()
    assert data["type"] == "error"
    assert "Unsupported" in data["detail"]


# --- P0-2: STREAM_END tests ---


def test_ws_stream_end_sends_partials(ws_client: TestClient, ws_service: MagicMock) -> None:
    """STREAM_END sends partial transcript events then a final transcription."""
    ws_service.transcribe_stream.return_value = [
        PartialTranscriptEvent(text="hello", is_final=False, segment_id=0),
        PartialTranscriptEvent(text="world", is_final=True, segment_id=1),
    ]
    wav_data = _make_wav_bytes()
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(wav_data)
        ws.send_text("STREAM_END")

        # First partial
        data1 = ws.receive_json()
        assert data1["type"] == "partial"
        assert data1["text"] == "hello"
        assert data1["is_final"] is False

        # Second partial (final segment)
        data2 = ws.receive_json()
        assert data2["type"] == "partial"
        assert data2["text"] == "world"
        assert data2["is_final"] is True

        # Final complete transcription
        data3 = ws.receive_json()
        assert data3["type"] == "transcription"
        assert "hello" in data3["text"]
        assert "world" in data3["text"]


def test_ws_stream_end_no_audio(ws_client: TestClient) -> None:
    """STREAM_END with no audio returns error."""
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text("STREAM_END")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "no audio" in data["detail"]


def test_ws_end_transcription_error(ws_client: TestClient, ws_service: MagicMock) -> None:
    """Generic exception during END transcription returns error JSON, not a silent disconnect."""
    ws_service.transcribe_audio_async = AsyncMock(
        side_effect=RuntimeError("model crashed")
    )
    wav_data = _make_wav_bytes()
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(wav_data)
        ws.send_text("END")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "Transcription failed" in data["detail"]

        # Connection should still be open for the next request
        ws.send_text("PING")
        pong = ws.receive_json()
        assert pong["type"] == "pong"


def test_ws_end_capacity_error_preserves_audio_for_retry(
    ws_client: TestClient, ws_service: MagicMock
) -> None:
    """Capacity failures retain audio so the client can retry END without re-upload."""
    ws_service.transcribe_audio_async = AsyncMock(
        side_effect=[InferenceCapacityError("busy"), _mock_result("retried successfully")]
    )
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(_make_wav_bytes())
        ws.send_text("END")
        assert ws.receive_json()["type"] == "error"
        ws.send_text("END")
        result = ws.receive_json()
        assert result["type"] == "transcription"
        assert result["text"] == "retried successfully"
    assert ws_service.transcribe_audio_async.call_count == 2


def test_ws_stream_capacity_error_preserves_audio_for_retry(
    ws_client: TestClient, ws_service: MagicMock
) -> None:
    """STREAM_END retries use the original buffered audio after capacity rejection."""
    ws_service.transcribe_stream.side_effect = [
        InferenceCapacityError("busy"),
        [PartialTranscriptEvent(text="recovered", is_final=True, segment_id=0)],
    ]
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(_make_wav_bytes())
        ws.send_text("STREAM_END")
        assert ws.receive_json()["type"] == "error"
        ws.send_text("STREAM_END")
        partial = ws.receive_json()
        assert partial["type"] == "partial"
        assert partial["text"] == "recovered"
        assert ws.receive_json()["type"] == "transcription"
    assert ws_service.transcribe_stream.call_count == 2


def test_ws_stream_end_transcription_error(ws_client: TestClient, ws_service: MagicMock) -> None:
    """Generic exception during STREAM_END returns error JSON, not a silent disconnect."""
    ws_service.transcribe_stream.side_effect = RuntimeError("model crashed")
    wav_data = _make_wav_bytes()
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(wav_data)
        ws.send_text("STREAM_END")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "Transcription failed" in data["detail"]

        # Connection should still be open
        ws.send_text("PING")
        pong = ws.receive_json()
        assert pong["type"] == "pong"


def test_ws_stream_end_unsupported_format(ws_client: TestClient) -> None:
    """STREAM_END with unknown magic bytes returns error when 'raw' not accepted."""
    mock_config = MagicMock()
    mock_config.audio_accepted_formats = ["wav", "webm", "ogg", "mp3", "flac"]
    mock_config.ws_max_audio_bytes = 50 * 1024 * 1024
    mock_config.ws_idle_timeout_seconds = 300.0
    mock_config.model_id = "large-v3"
    with patch("app.routers.ws.get_config", return_value=mock_config), ws_client.websocket_connect(
        "/ws/transcribe"
    ) as ws:
        ws.send_bytes(b"\x00\x00\x00\x00\x00\x00\x00\x00")
        ws.send_text("STREAM_END")
        data = ws.receive_json()
    assert data["type"] == "error"
    assert "Unsupported" in data["detail"]
