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

    def test_from_file_empty_bytes(self) -> None:
        """from_file with empty bytes returns empty Audio instead of crashing."""
        audio = Audio.from_file(b"")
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

    def test_peek_preserves_buffer_for_retry(self) -> None:
        buf = AudioBuffer(max_bytes=1024)
        assert buf.append(b"retry-me")
        assert buf.peek() == b"retry-me"
        assert not buf.is_empty
        assert buf.size == 8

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


# ---------------------------------------------------------------------------
# New tests for Bug 2 (validate_format raw PCM) and Bug 4 (resample linspace)
# ---------------------------------------------------------------------------


class TestValidateFormatRawPCM:
    """Bug 2: validate_format must return 'raw' when accepted_formats includes it."""

    def test_raw_pcm_accepted_when_raw_in_config(self) -> None:
        """Binary data with no magic bytes → 'raw' when 'raw' is in accepted_formats."""
        featureless = b"\x00\x01\x02\x03" * 50  # 200 bytes, no recognised magic
        result = AudioValidator.validate_format(featureless, ["wav", "flac", "raw"])
        assert result == "raw"

    def test_raw_pcm_rejected_when_raw_not_in_config(self) -> None:
        """Binary data with no magic bytes → ValueError when 'raw' not in accepted_formats."""
        featureless = b"\x00\x01\x02\x03" * 50
        with pytest.raises(ValueError, match="Unsupported audio format"):
            AudioValidator.validate_format(featureless, ["wav", "flac"])

    def test_raw_pcm_rejected_when_accepted_formats_none(self) -> None:
        """When accepted_formats is None (default), unknown data → ValueError."""
        featureless = b"\x00\x01\x02\x03" * 50
        with pytest.raises(ValueError, match="Unsupported audio format"):
            AudioValidator.validate_format(featureless)

    def test_known_format_takes_precedence_over_raw(self) -> None:
        """WAV magic bytes still return 'wav' even when 'raw' is in accepted_formats."""
        wav = _make_wav_bytes()
        result = AudioValidator.validate_format(wav, ["wav", "raw"])
        assert result == "wav"


class TestResampleLinspaceOffByOne:
    """Bug 4: np.linspace upper-bound fix for resampling."""

    def test_last_sample_interpolated_not_clamped(self) -> None:
        """After resampling a known ramp signal the last output sample must be
        correctly interpolated (not a clamp-duplicate of the second-to-last)."""
        # Build a 44100 Hz WAV with a linear ramp 0 → 32767 (ascending int16)
        sr_in = 44100
        n_in = sr_in  # 1 second → 44100 samples
        ramp_int16 = np.linspace(0, 32767, n_in, dtype=np.int16)

        buf = io.BytesIO()
        data_size = n_in * 2
        buf.write(b"RIFF")
        buf.write(struct.pack("<I", 36 + data_size))
        buf.write(b"WAVE")
        buf.write(b"fmt ")
        buf.write(
            struct.pack("<IHHIIHH", 16, 1, 1, sr_in, sr_in * 2, 2, 16)
        )
        buf.write(b"data")
        buf.write(struct.pack("<I", data_size))
        buf.write(ramp_int16.tobytes())
        wav = buf.getvalue()

        sr_out = 16000
        audio = Audio.from_file(wav, sample_rate=sr_out)

        # The resampled output should also be a ramp.  For a perfect ramp the
        # last output sample should be close to 1.0 (normalised from 32767).
        # With the off-by-one bug, np.interp clamps the out-of-range query to
        # the second-to-last input sample, so the last two outputs are equal.
        last = float(audio.data[-1])
        second_to_last = float(audio.data[-2])

        # Correctly interpolated: last sample is very close to 1.0
        assert last > 0.99, f"last sample {last} should be near 1.0"
        # With a strictly ascending ramp the last resampled sample must be
        # strictly greater than the second-to-last.  The old off-by-one bug
        # clamped the query to len(audio)-1, making the last two output samples
        # identical (or virtually so).
        assert last > second_to_last, (
            f"last ({last}) <= second-to-last ({second_to_last}), "
            "suggesting off-by-one clamping bug in resampling"
        )
