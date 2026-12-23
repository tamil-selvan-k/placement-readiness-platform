from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import TYPE_CHECKING

import numpy as np
from faster_whisper import BatchedInferencePipeline, WhisperModel

from app.audio import Audio
from app.protocol import PartialTranscriptEvent, SegmentResult, TranscriptionResult

if TYPE_CHECKING:
    from collections.abc import Generator

    from app.protocol import TranscriptionRequest
    from app.whisper_manager import WhisperModelManager

logger = logging.getLogger(__name__)


class InferenceCapacityError(Exception):
    """Raised when inference queue is full and cannot accept new jobs."""


class TranscriptionService:
    """Orchestrates audio decoding -> model inference -> result formatting.

    Uses WhisperModelManager for model lifecycle (ref-counted, auto-unloading)
    and BatchedInferencePipeline for efficient batched transcription.
    """

    def __init__(
        self,
        model_manager: WhisperModelManager,
        default_model_id: str,
        max_concurrent: int = 4,
        queue_size: int = 8,
    ) -> None:
        self._manager = model_manager
        self._default_model_id = default_model_id
        self._max_concurrent = max_concurrent
        self._queue_size = queue_size
        self._semaphore = threading.Semaphore(max_concurrent)
        self._async_semaphore: asyncio.Semaphore | None = None
        self._active_count = 0
        self._queued_count = 0
        self._count_lock = threading.Lock()
        # Pipeline cache: model_id → (id(whisper_instance), pipeline)
        # Re-created whenever the underlying WhisperModel instance changes
        # (i.e. after an unload/reload cycle).
        self._pipeline_cache: dict[str, tuple[int, BatchedInferencePipeline]] = {}
        self._pipeline_lock = threading.Lock()

    def _get_pipeline(self, model_id: str, model: WhisperModel) -> BatchedInferencePipeline:
        """Return a cached ``BatchedInferencePipeline`` for *model*.

        The pipeline is a lightweight stateless wrapper; creating a new one on
        every request is wasteful.  We cache per ``(model_id, id(model))`` so
        that a reload (new ``WhisperModel`` instance) automatically invalidates
        the stale entry.
        """
        model_key = id(model)
        with self._pipeline_lock:
            cached = self._pipeline_cache.get(model_id)
            if cached is not None and cached[0] == model_key:
                return cached[1]
            pipeline = BatchedInferencePipeline(model=model)
            self._pipeline_cache[model_id] = (model_key, pipeline)
            return pipeline

    def _get_async_semaphore(self) -> asyncio.Semaphore:
        if self._async_semaphore is None:
            self._async_semaphore = asyncio.Semaphore(
                self._max_concurrent + self._queue_size
            )
        return self._async_semaphore

    @property
    def active_inferences(self) -> int:
        return self._active_count

    @property
    def queued_inferences(self) -> int:
        return self._queued_count

    def transcribe_audio(
        self,
        audio_bytes: bytes,
        request: TranscriptionRequest,
    ) -> TranscriptionResult:
        with self._count_lock:
            if self._active_count + self._queued_count >= self._max_concurrent + self._queue_size:
                raise InferenceCapacityError("Inference queue is full")
            self._queued_count += 1

        self._semaphore.acquire()
        with self._count_lock:
            self._queued_count -= 1
            self._active_count += 1

        try:
            return self._do_transcribe(audio_bytes, request)
        finally:
            self._semaphore.release()
            with self._count_lock:
                self._active_count -= 1

    def _do_transcribe(
        self,
        audio_bytes: bytes,
        request: TranscriptionRequest,
    ) -> TranscriptionResult:
        model_id = request.model_id or self._default_model_id
        audio = Audio.from_file(audio_bytes, sample_rate=16000)

        if audio.is_empty:
            return TranscriptionResult(text="", language=request.language)

        # Pad with 1.5 s silence so Whisper's VAD closes the last speech segment.
        # faster-whisper default min_silence_duration_ms=2000 — without padding
        # the final words are clipped because the browser sends no trailing silence.
        silence = np.zeros(int(audio.sample_rate * 1.5), dtype=np.float32)
        audio = Audio(
            np.concatenate([audio.data, silence]),
            sample_rate=audio.sample_rate,
        )

        start = time.perf_counter()

        with self._manager.get_model(model_id) as whisper:
            pipeline = self._get_pipeline(model_id, whisper)
            segments_iter, info = pipeline.transcribe(
                audio.data,
                language=request.language,
                initial_prompt=request.initial_prompt,
                temperature=request.temperature,
                word_timestamps=request.word_timestamps,
                vad_filter=request.vad_filter,
                vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 400},
                without_timestamps=False,
            )
            segments = list(segments_iter)

        elapsed = time.perf_counter() - start
        text = "".join(s.text for s in segments).strip()

        logger.info(
            "Transcribed %.1fs audio in %.2fs (RTF=%.2f) lang=%s",
            audio.duration,
            elapsed,
            elapsed / max(audio.duration, 0.001),
            info.language,
        )

        return TranscriptionResult(
            text=text,
            language=info.language,
            duration=info.duration,
            segments=[
                SegmentResult(
                    id=s.id,
                    start=s.start,
                    end=s.end,
                    text=s.text,
                    avg_logprob=s.avg_logprob,
                    no_speech_prob=s.no_speech_prob,
                )
                for s in segments
            ],
        )

    def transcribe_stream(
        self,
        audio_bytes: bytes,
        request: TranscriptionRequest,
    ) -> Generator[PartialTranscriptEvent, None, None]:
        """Yield partial transcript events for each segment as it completes.

        Falls back to full transcription if streaming is not possible.
        The last event has is_final=True.
        """
        with self._count_lock:
            if self._active_count + self._queued_count >= self._max_concurrent + self._queue_size:
                raise InferenceCapacityError("Inference queue is full")
            self._queued_count += 1

        self._semaphore.acquire()
        with self._count_lock:
            self._queued_count -= 1
            self._active_count += 1

        try:
            yield from self._do_transcribe_stream(audio_bytes, request)
        finally:
            self._semaphore.release()
            with self._count_lock:
                self._active_count -= 1

    def _do_transcribe_stream(
        self,
        audio_bytes: bytes,
        request: TranscriptionRequest,
    ) -> Generator[PartialTranscriptEvent, None, None]:
        model_id = request.model_id or self._default_model_id
        audio = Audio.from_file(audio_bytes, sample_rate=16000)

        if audio.is_empty:
            yield PartialTranscriptEvent(text="", is_final=True, segment_id=None)
            return

        silence = np.zeros(int(audio.sample_rate * 1.5), dtype=np.float32)
        audio = Audio(
            np.concatenate([audio.data, silence]),
            sample_rate=audio.sample_rate,
        )

        try:
            with self._manager.get_model(model_id) as whisper:
                pipeline = self._get_pipeline(model_id, whisper)
                segments_iter, _info = pipeline.transcribe(
                    audio.data,
                    language=request.language,
                    initial_prompt=request.initial_prompt,
                    temperature=request.temperature,
                    word_timestamps=request.word_timestamps,
                    vad_filter=request.vad_filter,
                    vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 400},
                    without_timestamps=False,
                )
                last_segment = None
                for segment in segments_iter:
                    if last_segment is not None:
                        yield PartialTranscriptEvent(
                            text=last_segment.text,
                            is_final=False,
                            segment_id=last_segment.id,
                        )
                    last_segment = segment

                if last_segment is not None:
                    yield PartialTranscriptEvent(
                        text=last_segment.text,
                        is_final=True,
                        segment_id=last_segment.id,
                    )
                else:
                    yield PartialTranscriptEvent(text="", is_final=True, segment_id=None)
        except Exception:
            # Fall back to full transcription
            logger.warning("Streaming failed, falling back to full transcription")
            result = self._do_transcribe(audio_bytes, request)
            yield PartialTranscriptEvent(
                text=result.text,
                is_final=True,
                segment_id=None,
            )

    async def transcribe_audio_async(
        self,
        audio_bytes: bytes,
        request: TranscriptionRequest,
    ) -> TranscriptionResult:
        """Async wrapper that handles semaphore and runs inference in a thread."""
        sem = self._get_async_semaphore()
        if sem.locked():
            raise InferenceCapacityError("Inference queue is full")
        async with sem:
            return await asyncio.to_thread(
                self.transcribe_audio, audio_bytes, request
            )
