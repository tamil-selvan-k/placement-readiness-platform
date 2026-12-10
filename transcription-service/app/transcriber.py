from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from faster_whisper import BatchedInferencePipeline

from app.audio import Audio
from app.protocol import SegmentResult, TranscriptionResult

if TYPE_CHECKING:
    from app.protocol import TranscriptionRequest
    from app.whisper_manager import WhisperModelManager

logger = logging.getLogger(__name__)


class TranscriptionService:
    """Orchestrates audio decoding -> model inference -> result formatting.

    Uses WhisperModelManager for model lifecycle (ref-counted, auto-unloading)
    and BatchedInferencePipeline for efficient batched transcription.
    """

    def __init__(self, model_manager: WhisperModelManager, default_model_id: str) -> None:
        self._manager = model_manager
        self._default_model_id = default_model_id

    def transcribe_audio(
        self,
        audio_bytes: bytes,
        request: TranscriptionRequest,
    ) -> TranscriptionResult:
        model_id = request.model_id or self._default_model_id
        audio = Audio.from_file(audio_bytes, sample_rate=16000)

        if audio.is_empty:
            return TranscriptionResult(text="", language=request.language)

        start = time.perf_counter()

        with self._manager.get_model(model_id) as whisper:
            pipeline = BatchedInferencePipeline(model=whisper)
            segments_iter, info = pipeline.transcribe(
                audio.data,
                language=request.language,
                initial_prompt=request.initial_prompt,
                temperature=request.temperature,
                word_timestamps=request.word_timestamps,
                vad_filter=request.vad_filter,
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
