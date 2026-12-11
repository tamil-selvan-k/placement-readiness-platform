from __future__ import annotations

import io
import struct

import numpy as np
import pytest

from app.audio import Audio, AudioBuffer, AudioValidator


class TestAudio:
    def test_from_raw_pcm_basic(self) -> None:
        int16_data = np.array([0, 16384, -16384, 32767], dtype=np.int16)
        audio = Audio.from_raw_pcm(int16_data.tobytes())
        assert audio.sample_rate == 16000
        assert len(audio.data) == 4
        assert abs(audio.data[1] - 0.5) < 0.001
        assert abs(audio.data[2] + 0.5) < 0.001

    def test_from_raw_pcm_empty(self) -> None:
        audio = Audio.from_raw_pcm(b"")
        assert audio.is_empty
        assert audio.duration == 0.0

    def test_from_file_wav(self) -> None:
        sample_rate = 16000
        n_samples = 800
        t = np.linspace(0, 0.05, n_samples, endpoint=False)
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
        audio = Audio.from_file(buf.getvalue())
        assert not audio.is_empty
        assert abs(audio.duration - 0.05) < 0.01

    def test_duration(self) -> None:
        data = np.zeros(16000, dtype=np.float32)
        audio = Audio(data=data, sample_rate=16000)
        assert audio.duration == 1.0

    def test_duration_empty(self) -> None:
        audio = Audio(data=np.array([], dtype=np.float32))
        assert audio.duration == 0.0

    def test_as_bytes(self) -> None:
        data = np.array([0.5, -0.5], dtype=np.float32)
        audio = Audio(data=data, sample_rate=16000)
        result = audio.as_bytes()
        values = np.frombuffer(result, dtype=np.int16)
        assert values[0] > 0
        assert values[1] < 0

    def test_from_raw_pcm_roundtrip(self) -> None:
        data = np.array([0.5, -0.5], dtype=np.float32)
        audio = Audio(data=data, sample_rate=16000)
        raw = audio.as_bytes()
        restored = Audio.from_raw_pcm(raw)
        assert len(restored.data) == 2
        assert abs(restored.data[0] - 0.5) < 0.001


class TestAudioBuffer:
    def test_empty_on_init(self) -> None:
        buf = AudioBuffer(max_bytes=1024)
        assert buf.is_empty
        assert buf.size == 0

    def test_append_and_consume(self) -> None:
        buf = AudioBuffer(max_bytes=1024)
        assert buf.append(b"hello")
        assert not buf.is_empty
        assert buf.size == 5
        data = buf.consume()
        assert data == b"hello"
        assert buf.is_empty

    def test_append_exceeds_max(self) -> None:
        buf = AudioBuffer(max_bytes=10)
        assert buf.append(b"12345")
        assert not buf.append(b"123456")
        assert buf.size == 5

    def test_clear(self) -> None:
        buf = AudioBuffer(max_bytes=1024)
        buf.append(b"data")
        buf.clear()
        assert buf.is_empty

    def test_multiple_appends(self) -> None:
        buf = AudioBuffer(max_bytes=1024)
        buf.append(b"aaa")
        buf.append(b"bbb")
        assert buf.size == 6
        data = buf.consume()
        assert data == b"aaabbb"

    def test_consume_empties_buffer(self) -> None:
        buf = AudioBuffer(max_bytes=1024)
        buf.append(b"data")
        result = buf.consume()
        assert result == b"data"
        assert buf.is_empty
        assert buf.size == 0


def _make_wav_bytes(
    duration: float = 0.1,
    sample_rate: int = 16000,
    channels: int = 1,
    bit_depth: int = 16,
) -> bytes:
    """Create a valid WAV file in memory."""
    n_samples = int(sample_rate * duration)
    t = np.linspace(0, duration, n_samples, endpoint=False)
    raw = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
    if channels == 2:
        raw = np.column_stack([raw, raw]).flatten().astype(np.int16)
    buf = io.BytesIO()
    bytes_per_sample = bit_depth // 8
    block_align = bytes_per_sample * channels
    data_size = n_samples * block_align
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_size))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack(
        "<IHHIIHH", 16, 1, channels, sample_rate,
        sample_rate * block_align, block_align, bit_depth,
    ))
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    if channels == 2:
        buf.write(raw.tobytes())
    else:
        buf.write(raw.tobytes())
    return buf.getvalue()


class TestAudioValidator:
    """P0-1: AudioValidator format detection and PCM validation."""

    def test_validate_wav(self) -> None:
        wav = _make_wav_bytes()
        assert AudioValidator.validate_format(wav) == "wav"

    def test_validate_ogg(self) -> None:
        # OggS magic bytes
        data = b"OggS" + b"\x00" * 100
        assert AudioValidator.validate_format(data) == "ogg"

    def test_validate_flac(self) -> None:
        data = b"fLaC" + b"\x00" * 100
        assert AudioValidator.validate_format(data) == "flac"

    def test_validate_mp3_id3(self) -> None:
        data = b"ID3" + b"\x00" * 100
        assert AudioValidator.validate_format(data) == "mp3"

    def test_validate_mp3_sync(self) -> None:
        # MP3 frame sync: 0xFF 0xFB
        data = b"\xff\xfb" + b"\x00" * 100
        assert AudioValidator.validate_format(data) == "mp3"

    def test_validate_webm(self) -> None:
        # WebM/EBML magic: 0x1A45DFA3
        data = b"\x1a\x45\xdf\xa3" + b"\x00" * 100
        assert AudioValidator.validate_format(data) == "webm"

    def test_validate_unsupported_format(self) -> None:
        with pytest.raises(ValueError, match="Unsupported audio format"):
            AudioValidator.validate_format(b"\x00\x00\x00\x00\x00\x00")

    def test_validate_too_short(self) -> None:
        with pytest.raises(ValueError, match="too short"):
            AudioValidator.validate_format(b"\x00\x01")

    def test_validate_raw_pcm_aligned(self) -> None:
        # 16-bit mono: each sample is 2 bytes
        raw = b"\x00\x01" * 100  # 200 bytes, divisible by 2
        AudioValidator.validate_raw_pcm(raw, bit_depth=16, channels=1)

    def test_validate_raw_pcm_misaligned(self) -> None:
        raw = b"\x00\x01\x02"  # 3 bytes, not divisible by 2
        with pytest.raises(ValueError, match="not a multiple"):
            AudioValidator.validate_raw_pcm(raw, bit_depth=16, channels=1)

    def test_validate_raw_pcm_stereo(self) -> None:
        # 16-bit stereo: frame size = 4 bytes
        raw = b"\x00\x01\x02\x03" * 10  # 40 bytes, divisible by 4
        AudioValidator.validate_raw_pcm(raw, bit_depth=16, channels=2)

    def test_validate_raw_pcm_stereo_misaligned(self) -> None:
        raw = b"\x00\x01\x02\x03\x05"  # 5 bytes, not divisible by 4
        with pytest.raises(ValueError, match="not a multiple"):
            AudioValidator.validate_raw_pcm(raw, bit_depth=16, channels=2)


class TestAudioEndToEnd:
    """P1-3: End-to-end audio decoding tests with real payloads."""

    def test_wav_from_file_sample_count(self) -> None:
        """WAV decoded via from_file has correct sample count and duration."""
        sr = 16000
        dur = 0.1
        wav = _make_wav_bytes(duration=dur, sample_rate=sr)
        audio = Audio.from_file(wav, sample_rate=sr)
        expected_samples = int(sr * dur)
        assert len(audio.data) == expected_samples
        assert abs(audio.duration - dur) < 0.01

    def test_wav_from_file_data_range(self) -> None:
        """Decoded float32 data should be in [-1, 1] range."""
        wav = _make_wav_bytes(duration=0.1, sample_rate=16000)
        audio = Audio.from_file(wav)
        assert audio.data.min() >= -1.0
        assert audio.data.max() <= 1.0

    def test_raw_pcm_sample_count(self) -> None:
        """Raw PCM decoded via from_raw_pcm has correct sample count."""
        n_samples = 1600
        int16_data = np.zeros(n_samples, dtype=np.int16)
        audio = Audio.from_raw_pcm(int16_data.tobytes())
        assert len(audio.data) == n_samples
        assert abs(audio.duration - n_samples / 16000) < 0.001

    def test_raw_pcm_data_range(self) -> None:
        """Raw PCM converted to float32 is in [-1, 1] range."""
        int16_data = np.array([32767, -32768, 0], dtype=np.int16)
        audio = Audio.from_raw_pcm(int16_data.tobytes())
        assert audio.data[0] > 0.99
        assert audio.data[1] <= -1.0
        assert audio.data[2] == 0.0

    def test_stereo_wav_downmix_to_mono(self) -> None:
        """Stereo WAV should be downmixed to mono."""
        wav = _make_wav_bytes(duration=0.1, sample_rate=16000, channels=2)
        audio = Audio.from_file(wav, sample_rate=16000)
        # After downmix, should be 1D mono data
        assert audio.data.ndim == 1
        expected_samples = int(16000 * 0.1)
        assert len(audio.data) == expected_samples

    def test_resampling_44100_to_16000(self) -> None:
        """44100Hz WAV should be resampled to 16000Hz."""
        wav = _make_wav_bytes(duration=0.1, sample_rate=44100)
        audio = Audio.from_file(wav, sample_rate=16000)
        assert audio.sample_rate == 16000
        expected_samples = int(16000 * 0.1)
        # Allow some tolerance due to interpolation
        assert abs(len(audio.data) - expected_samples) <= 2
