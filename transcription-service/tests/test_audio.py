from __future__ import annotations

import io
import struct

import numpy as np

from app.audio import Audio, AudioBuffer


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
