from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel


class SegmentResult(BaseModel):
    id: int
    start: float
    end: float
    text: str
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0


class TranscriptionResult(BaseModel):
    text: str
    language: str | None = None
    duration: float | None = None
    segments: list[SegmentResult] = []


class TranscriptionRequest(BaseModel):
    model_id: str = "large-v3"
    language: str | None = None
    temperature: float = 0.0
    word_timestamps: bool = False
    vad_filter: bool = True
    initial_prompt: str | None = None


class PartialTranscriptEvent(BaseModel):
    type: str = "partial"
    text: str
    is_final: bool = False
    segment_id: int | None = None


class TranscriptionHandler(Protocol):
    def transcribe_audio(
        self,
        audio_bytes: bytes,
        request: TranscriptionRequest,
    ) -> TranscriptionResult: ...
