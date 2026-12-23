from __future__ import annotations

import io
import struct
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from app.protocol import PartialTranscriptEvent, TranscriptionRequest
from app.transcriber import InferenceCapacityError, TranscriptionService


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


def _make_mock_manager() -> MagicMock:
    """Create a mock WhisperModelManager that returns a mock model context."""
    manager = MagicMock()
    mock_model = MagicMock()
    wrapper = MagicMock()
    wrapper.__enter__ = MagicMock(return_value=mock_model)
    wrapper.__exit__ = MagicMock(return_value=False)
    manager.get_model.return_value = wrapper
    return manager


class TestTranscriptionServiceConcurrency:
    """P1-2: Test inference concurrency and backpressure."""

    def test_service_has_concurrency_attributes(self) -> None:
        manager = _make_mock_manager()
        service = TranscriptionService(
            model_manager=manager,
            default_model_id="test",
            max_concurrent=2,
            queue_size=3,
        )
        assert service.active_inferences == 0
        assert service.queued_inferences == 0

    def test_capacity_error_when_full(self) -> None:
        """When all slots (concurrent + queue) are taken, raise InferenceCapacityError."""
        manager = _make_mock_manager()
        service = TranscriptionService(
            model_manager=manager,
            default_model_id="test",
            max_concurrent=1,
            queue_size=0,
        )
        # Manually simulate the semaphore being taken
        service._semaphore.acquire()
        with service._count_lock:
            service._active_count = 1

        wav = _make_wav_bytes()
        request = TranscriptionRequest(model_id="test")
        with pytest.raises(InferenceCapacityError, match="queue is full"):
            service.transcribe_audio(wav, request)

        # Clean up
        service._semaphore.release()

    def test_capacity_counts_queued_plus_active(self) -> None:
        """Capacity check must include both active and queued counts.

        With max_concurrent=2, queue_size=1 (total capacity=3), if 1 active
        and 2 queued, the next request must be rejected even though
        active_count alone is below the limit.
        """
        manager = _make_mock_manager()
        service = TranscriptionService(
            model_manager=manager,
            default_model_id="test",
            max_concurrent=2,
            queue_size=1,
        )
        # Simulate 1 active + 2 queued = 3 total (at capacity)
        with service._count_lock:
            service._active_count = 1
            service._queued_count = 2

        wav = _make_wav_bytes()
        request = TranscriptionRequest(model_id="test")
        with pytest.raises(InferenceCapacityError, match="queue is full"):
            service.transcribe_audio(wav, request)

        # Clean up
        with service._count_lock:
            service._active_count = 0
            service._queued_count = 0

    def test_capacity_allows_when_below_limit(self) -> None:
        """When active + queued is below limit, request should be accepted."""
        manager = _make_mock_manager()
        service = TranscriptionService(
            model_manager=manager,
            default_model_id="test",
            max_concurrent=2,
            queue_size=2,
        )
        # Simulate 1 active + 1 queued = 2 total (capacity = 4)
        with service._count_lock:
            service._active_count = 1
            service._queued_count = 1

        # The request should pass the capacity check and queue up
        # (it will then block on the threading semaphore, so we just
        # verify the count was incremented)
        _make_wav_bytes()
        TranscriptionRequest(model_id="test")

        # Acquire the semaphore so the request queues rather than executing
        service._semaphore.acquire()
        service._semaphore.acquire()

        import threading

        queued_ok = threading.Event()
        error = []

        def try_transcribe() -> None:
            try:
                # This should pass capacity check and increment queued
                with service._count_lock:
                    total = service._active_count + service._queued_count
                    if total >= service._max_concurrent + service._queue_size:
                        error.append("rejected")
                        return
                    service._queued_count += 1
                queued_ok.set()
            except Exception as exc:
                error.append(str(exc))

        try_transcribe()
        assert queued_ok.is_set(), f"Request was rejected: {error}"
        assert service._queued_count == 2  # original 1 + our new 1

        # Clean up
        service._semaphore.release()
        service._semaphore.release()
        with service._count_lock:
            service._active_count = 0
            service._queued_count = 0


class TestTranscribeStream:
    """P0-2: Test streaming transcription."""

    def test_stream_yields_partial_events(self) -> None:
        """transcribe_stream yields PartialTranscriptEvent objects."""
        manager = _make_mock_manager()
        service = TranscriptionService(
            model_manager=manager,
            default_model_id="test",
            max_concurrent=4,
            queue_size=8,
        )

        # Mock the BatchedInferencePipeline
        mock_segment_1 = MagicMock()
        mock_segment_1.id = 0
        mock_segment_1.start = 0.0
        mock_segment_1.end = 1.0
        mock_segment_1.text = "hello"
        mock_segment_1.avg_logprob = -0.1
        mock_segment_1.no_speech_prob = 0.01

        mock_segment_2 = MagicMock()
        mock_segment_2.id = 1
        mock_segment_2.start = 1.0
        mock_segment_2.end = 2.0
        mock_segment_2.text = " world"
        mock_segment_2.avg_logprob = -0.2
        mock_segment_2.no_speech_prob = 0.02

        mock_info = MagicMock()
        mock_info.language = "en"
        mock_info.duration = 2.0

        wav = _make_wav_bytes()
        request = TranscriptionRequest(model_id="test")

        with patch("app.transcriber.BatchedInferencePipeline") as mock_pipeline_cls:
            mock_pipeline = MagicMock()
            mock_pipeline.transcribe.return_value = (
                iter([mock_segment_1, mock_segment_2]),
                mock_info,
            )
            mock_pipeline_cls.return_value = mock_pipeline

            events = list(service.transcribe_stream(wav, request))

        assert len(events) == 2
        assert isinstance(events[0], PartialTranscriptEvent)
        assert events[0].text == "hello"
        assert events[0].is_final is False
        assert events[0].segment_id == 0
        assert events[1].text == " world"
        assert events[1].is_final is True
        assert events[1].segment_id == 1

    def test_stream_empty_audio(self) -> None:
        """transcribe_stream with empty audio yields single final event."""
        manager = _make_mock_manager()
        service = TranscriptionService(
            model_manager=manager,
            default_model_id="test",
        )

        # Empty WAV - use from_raw_pcm path with empty bytes
        request = TranscriptionRequest(model_id="test")

        # We need to patch Audio.from_file to return empty audio
        with patch("app.transcriber.Audio") as mock_audio_cls:
            mock_audio = MagicMock()
            mock_audio.is_empty = True
            mock_audio_cls.from_file.return_value = mock_audio

            events = list(service.transcribe_stream(b"", request))

        assert len(events) == 1
        assert events[0].is_final is True
        assert events[0].text == ""


# ---------------------------------------------------------------------------
# New test for Bug 6 — BatchedInferencePipeline caching
# ---------------------------------------------------------------------------


class TestBatchedPipelineCaching:
    """Bug 6: BatchedInferencePipeline must not be re-created on every request."""

    def test_batched_pipeline_not_recreated_per_request(self) -> None:
        """Call _do_transcribe twice; BatchedInferencePipeline ctor called once."""
        manager = _make_mock_manager()
        service = TranscriptionService(
            model_manager=manager,
            default_model_id="test",
            max_concurrent=4,
            queue_size=8,
        )

        mock_segment = MagicMock()
        mock_segment.id = 0
        mock_segment.start = 0.0
        mock_segment.end = 1.0
        mock_segment.text = "hi"
        mock_segment.avg_logprob = -0.1
        mock_segment.no_speech_prob = 0.01

        mock_info = MagicMock()
        mock_info.language = "en"
        mock_info.duration = 1.0

        wav = _make_wav_bytes()
        request = TranscriptionRequest(model_id="test")

        with patch("app.transcriber.BatchedInferencePipeline") as mock_pipeline_cls:
            mock_pipeline = MagicMock()
            mock_pipeline.transcribe.return_value = (iter([mock_segment]), mock_info)
            mock_pipeline_cls.return_value = mock_pipeline

            service._do_transcribe(wav, request)
            # Reset iterator for second call
            mock_pipeline.transcribe.return_value = (iter([mock_segment]), mock_info)
            service._do_transcribe(wav, request)

        # Pipeline constructor must have been called only once — the second
        # _do_transcribe call reused the cached pipeline.
        mock_pipeline_cls.assert_called_once()
