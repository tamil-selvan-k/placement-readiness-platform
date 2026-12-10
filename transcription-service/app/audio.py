from __future__ import annotations

import io
from typing import TYPE_CHECKING, cast

import numpy as np
import soundfile as sf

if TYPE_CHECKING:
    from numpy.typing import NDArray

SAMPLE_RATE = 16000


class Audio:
    """Audio container wrapping float32 numpy data at a given sample rate."""

    def __init__(
        self,
        data: NDArray[np.float32],
        sample_rate: int = SAMPLE_RATE,
    ) -> None:
        self.data = data
        self.sample_rate = sample_rate

    @property
    def duration(self) -> float:
        if len(self.data) == 0:
            return 0.0
        return len(self.data) / self.sample_rate

    @property
    def is_empty(self) -> bool:
        return len(self.data) == 0

    def as_bytes(self) -> bytes:
        return (self.data * 32767).astype(np.int16).tobytes()

    @classmethod
    def from_raw_pcm(
        cls,
        raw_bytes: bytes,
        sample_rate: int = SAMPLE_RATE,
    ) -> Audio:
        if not raw_bytes:
            return cls(data=np.array([], dtype=np.float32), sample_rate=sample_rate)
        audio_int16 = np.frombuffer(raw_bytes, dtype=np.int16)
        return cls(audio_int16.astype(np.float32) / 32768.0, sample_rate=sample_rate)

    @classmethod
    def from_file(cls, file_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> Audio:
        buf = io.BytesIO(file_bytes)
        try:
            data, file_sr = sf.read(buf, dtype="float32")
        except RuntimeError:
            from faster_whisper.audio import decode_audio

            buf.seek(0)
            data = decode_audio(buf, sampling_rate=sample_rate)
            return cls(cast("NDArray[np.float32]", data), sample_rate=sample_rate)
        if data.ndim > 1:
            data = data.mean(axis=1)
        audio_data = data.astype(np.float32)
        if int(file_sr) != sample_rate:
            ratio = sample_rate / file_sr
            target_length = int(len(audio_data) * ratio)
            audio_data = np.interp(
                np.linspace(0, len(audio_data), target_length),
                np.arange(len(audio_data)),
                audio_data,
            ).astype(np.float32)
        return cls(audio_data, sample_rate=sample_rate)

    @classmethod
    def from_soundfile(
        cls,
        raw_bytes: bytes,
        sample_rate: int = SAMPLE_RATE,
        fmt: str = "RAW",
        subtype: str = "PCM_16",
        channels: int = 1,
    ) -> Audio:
        data, _ = sf.read(
            io.BytesIO(raw_bytes),
            samplerate=sample_rate,
            format=fmt,
            channels=channels,
            subtype=subtype,
            endian="LITTLE",
            dtype="float32",
        )
        return cls(cast("NDArray[np.float32]", data), sample_rate=sample_rate)


class AudioBuffer:
    """Accumulates streaming audio chunks for WebSocket transcription."""

    def __init__(self, max_bytes: int) -> None:
        self._chunks: bytearray = bytearray()
        self._max_bytes = max_bytes

    @property
    def size(self) -> int:
        return len(self._chunks)

    @property
    def is_empty(self) -> bool:
        return len(self._chunks) == 0

    def append(self, chunk: bytes) -> bool:
        if len(self._chunks) + len(chunk) > self._max_bytes:
            return False
        self._chunks.extend(chunk)
        return True

    def consume(self) -> bytes:
        data = bytes(self._chunks)
        self._chunks = bytearray()
        return data

    def clear(self) -> None:
        self._chunks = bytearray()
