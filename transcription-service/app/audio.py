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
        if not file_bytes:
            return cls(data=np.array([], dtype=np.float32), sample_rate=sample_rate)

        buf = io.BytesIO(file_bytes)
        try:
            data, file_sr = sf.read(buf, dtype="float32")
        except RuntimeError:
            import gc
            import itertools
            import os
            import tempfile

            import av
            import av.audio.resampler

            # av cannot open BytesIO reliably on all platforms — write to a
            # named temp file so FFmpeg gets a seekable file descriptor.
            suffix = ".webm"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(file_bytes)
                tmp_path = tmp.name
            try:
                # Replicate faster_whisper.decode_audio without the
                # metadata_errors kwarg — PyAV ≥13 removed that parameter.
                resampler = av.audio.resampler.AudioResampler(
                    format="s16", layout="mono", rate=sample_rate
                )
                raw_buf = io.BytesIO()
                dtype = None
                with av.open(tmp_path, mode="r") as container:
                    frames = container.decode(audio=0)
                    # skip invalid frames
                    def _safe(it):  # type: ignore[no-untyped-def]
                        while True:
                            try:
                                yield next(it)
                            except StopIteration:
                                break
                            except av.error.InvalidDataError:
                                continue
                    for frame in itertools.chain.from_iterable(
                        resampler.resample(f) for f in itertools.chain(_safe(frames), [None])  # type: ignore[no-untyped-call]
                    ):
                        arr = frame.to_ndarray()
                        dtype = arr.dtype
                        raw_buf.write(arr)
                del resampler
                gc.collect()
                if dtype is None:
                    raise ValueError("No audio frames decoded")
                audio_arr = np.frombuffer(raw_buf.getbuffer(), dtype=dtype)
                data = audio_arr.astype(np.float32) / 32768.0
            except Exception as exc:
                raise ValueError(
                    f"Failed to decode audio ({len(file_bytes)} bytes, "
                    f"magic={file_bytes[:4].hex()}): {exc}"
                ) from exc
            finally:
                os.unlink(tmp_path)
            return cls(cast("NDArray[np.float32]", data), sample_rate=sample_rate)
        if data.ndim > 1:
            data = data.mean(axis=1)
        audio_data = data.astype(np.float32)
        if int(file_sr) != sample_rate:
            ratio = sample_rate / file_sr
            target_length = int(len(audio_data) * ratio)
            # Use len-1 as the upper bound so the last query point equals the
            # last valid index; using len(audio_data) would generate an
            # out-of-range query that np.interp clamps to the last sample,
            # duplicating it rather than interpolating correctly.
            audio_data = np.interp(
                np.linspace(0, len(audio_data) - 1, target_length),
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


class AudioValidator:
    """Validates incoming audio frames by sniffing magic bytes and checking alignment."""

    # Magic byte signatures for supported formats.
    # WebM/MKV EBML header can appear as 1a 45 df a3 (full EBML DocType element)
    # or 45 df a3 ... (when the leading 0x1a sync byte is absent in mid-stream
    # chunks accumulated by the browser's MediaRecorder).
    _SIGNATURES: list[tuple[bytes, int, str]] = [
        (b"RIFF", 0, "wav"),
        (b"OggS", 0, "ogg"),
        (b"fLaC", 0, "flac"),
        (b"ID3", 0, "mp3"),
        (b"\x1a\x45\xdf\xa3", 0, "webm"),
        (b"\x45\xdf\xa3", 0, "webm"),
    ]

    @staticmethod
    def validate_format(
        file_bytes: bytes,
        accepted_formats: list[str] | None = None,
    ) -> str:
        """Sniff the audio format from magic bytes.

        Returns the format name or raises ValueError for unsupported formats.

        When *accepted_formats* includes ``"raw"``, any data that does not match
        a known magic-byte signature is assumed to be raw PCM and ``"raw"`` is
        returned instead of raising.  This makes raw PCM opt-in rather than
        silently rejected.
        """
        if len(file_bytes) < 4:
            raise ValueError("Audio data too short to identify format")

        for signature, offset, fmt in AudioValidator._SIGNATURES:
            end = offset + len(signature)
            if len(file_bytes) >= end and file_bytes[offset:end] == signature:
                return fmt

        # MP3 frame sync: 0xFF 0xFB/0xFA/0xF3/0xF2/0xE0-0xFF (sync word)
        if file_bytes[0] == 0xFF and (file_bytes[1] & 0xE0) == 0xE0:
            return "mp3"

        # No magic bytes matched.  If the caller opts in to raw PCM, treat the
        # payload as raw rather than rejecting it outright.
        if accepted_formats is not None and "raw" in accepted_formats:
            return "raw"

        raise ValueError(
            f"Unsupported audio format (magic bytes: {file_bytes[:4].hex()})"
        )

    @staticmethod
    def validate_raw_pcm(
        raw_bytes: bytes,
        bit_depth: int = 16,
        channels: int = 1,
    ) -> None:
        """Check that raw PCM byte length is a multiple of (bit_depth // 8 * channels).

        Raises ValueError if not aligned.
        """
        frame_size = (bit_depth // 8) * channels
        if len(raw_bytes) % frame_size != 0:
            raise ValueError(
                f"Raw PCM data length {len(raw_bytes)} is not a multiple of "
                f"frame size {frame_size} (bit_depth={bit_depth}, channels={channels})"
            )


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

    def peek(self) -> bytes:
        """Return buffered bytes without clearing them, allowing safe retries."""
        return bytes(self._chunks)

    def consume(self) -> bytes:
        data = self.peek()
        self.clear()
        return data

    def clear(self) -> None:
        self._chunks = bytearray()
