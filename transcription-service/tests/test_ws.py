from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient

from app.dependencies import get_config, get_model_manager, get_transcription_service
from app.protocol import SegmentResult, TranscriptionResult
from app.transcriber import TranscriptionService

if TYPE_CHECKING:
    from collections.abc import Generator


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
    mock.transcribe_audio.return_value = _mock_result()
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
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(b"\x00\x01" * 100)
        ws.send_text("END")
        data = ws.receive_json()
        assert data["type"] == "transcription"
        assert data["text"] == "hello world"
        assert data["language"] == "en"
        assert len(data["segments"]) == 1
    ws_service.transcribe_audio.assert_called_once()


def test_ws_end_no_audio(ws_client: TestClient) -> None:
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text("END")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "no audio" in data["detail"]


def test_ws_reset(ws_client: TestClient, ws_service: MagicMock) -> None:
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(b"\x00\x01" * 100)
        ws.send_text("RESET")
        data = ws.receive_json()
        assert data["type"] == "reset"

        ws.send_text("END")
        data = ws.receive_json()
        assert data["type"] == "error"
        assert "no audio" in data["detail"]
    ws_service.transcribe_audio.assert_not_called()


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
    ws_service.transcribe_audio.side_effect = [
        _mock_result("first"),
        _mock_result("second"),
    ]
    with ws_client.websocket_connect("/ws/transcribe") as ws:
        ws.send_bytes(b"\x00\x01" * 50)
        ws.send_text("END")
        data1 = ws.receive_json()
        assert data1["text"] == "first"

        ws.send_bytes(b"\x00\x01" * 50)
        ws.send_text("END")
        data2 = ws.receive_json()
        assert data2["text"] == "second"
    assert ws_service.transcribe_audio.call_count == 2
