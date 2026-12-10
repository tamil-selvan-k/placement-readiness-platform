from __future__ import annotations

import io
import struct
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from httpx import AsyncClient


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
    assert response.json()["status"] == "healthy"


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
    mock_transcription_service.transcribe_audio.assert_called_once()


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
    call_args = mock_transcription_service.transcribe_audio.call_args
    request = call_args[0][1]
    assert request.language == "fr"


async def test_transcribe_service_error(
    client: AsyncClient, mock_transcription_service: MagicMock
) -> None:
    mock_transcription_service.transcribe_audio.side_effect = RuntimeError("model crash")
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
