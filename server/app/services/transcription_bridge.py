"""Transcription bridge and speech analysis (Phase 9.6).

The bridge POSTs audio to the transcription-service and tracks the job in the
platform database. Speech analysis runs in two stages:
  1. Heuristic (synchronous): word-count-based metrics.
  2. LLM (asynchronous / background): clarity and relevance scores.
"""

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.models.ai import TranscriptionAttempt, TranscriptionJob
from app.models.enums import AsyncStatus, LLMOperationType, TranscriptionStatus
from app.schemas.ai import SpeechAnalysisResult
from app.services.llm import LLMError, LLMService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Filler-word vocabulary (content-neutral, not culturally biased)
# ---------------------------------------------------------------------------

_FILLER_WORDS: frozenset[str] = frozenset(
    {
        "um", "uh", "er", "ah", "like", "basically", "literally",
        "actually", "right", "okay", "so", "well", "you know",
    }
)

# Assumed average response duration in seconds (used when no timing data is available)
_ASSUMED_DURATION_SECONDS: float = 180.0


class TranscriptionError(Exception):
    """Raised when the transcription-service returns an error."""


class TranscriptionBridge:
    """Bridge between the platform API and the transcription microservice."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def transcribe(
        self,
        db: AsyncSession,
        audio_bytes: bytes,
        mime_type: str,
        candidate_response_id: uuid.UUID,
    ) -> str:
        """Transcribe audio and return the transcript text.

        Creates TranscriptionJob + TranscriptionAttempt rows and updates their
        status on completion or failure.

        Raises:
            TranscriptionError: if the transcription-service returns an error.
        """
        # Create or reuse TranscriptionJob for this response
        tj_result = await db.execute(
            select(TranscriptionJob).where(
                TranscriptionJob.candidate_response_id == candidate_response_id
            )
        )
        job = tj_result.scalar_one_or_none()
        if job is None:
            job = TranscriptionJob(
                id=str(uuid.uuid4()),
                candidate_response_id=candidate_response_id,
                transcription_status=TranscriptionStatus.RUNNING,
                started_at=datetime.now(UTC),
            )
            db.add(job)
            await db.flush()
        else:
            job.transcription_status = TranscriptionStatus.RUNNING
            job.started_at = datetime.now(UTC)

        # Determine attempt number
        count_result = await db.execute(
            select(TranscriptionAttempt).where(
                TranscriptionAttempt.transcription_job_id == job.id
            )
        )
        existing_attempts = list(count_result.scalars().all())
        attempt_num = len(existing_attempts) + 1

        attempt = TranscriptionAttempt(
            id=str(uuid.uuid4()),
            transcription_job_id=job.id,
            attempt_number=attempt_num,
            attempt_status=TranscriptionStatus.RUNNING,
            started_at=datetime.now(UTC),
        )
        db.add(attempt)
        await db.flush()

        try:
            transcript_text = await self._post_audio(audio_bytes, mime_type)

            attempt.attempt_status = TranscriptionStatus.SUCCEEDED
            attempt.completed_at = datetime.now(UTC)
            job.transcript_text = transcript_text
            job.transcription_status = TranscriptionStatus.SUCCEEDED
            job.completed_at = datetime.now(UTC)
            await db.commit()

            return transcript_text

        except (httpx.HTTPStatusError, httpx.RequestError, TranscriptionError) as exc:
            attempt.attempt_status = TranscriptionStatus.FAILED
            attempt.error_message = str(exc)
            attempt.completed_at = datetime.now(UTC)
            job.transcription_status = TranscriptionStatus.FAILED
            job.error_message = str(exc)
            await db.commit()
            raise TranscriptionError(str(exc)) from exc

    async def _post_audio(self, audio_bytes: bytes, mime_type: str) -> str:
        """POST audio bytes to the transcription service and return the transcript."""
        headers: dict[str, str] = {}
        if self._settings.TRANSCRIPTION_SERVICE_AUTH_TOKEN:
            headers["Authorization"] = f"Bearer {self._settings.TRANSCRIPTION_SERVICE_AUTH_TOKEN}"
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self._settings.TRANSCRIPTION_SERVICE_URL}/transcribe",
                files={"audio": ("audio", audio_bytes, mime_type)},
                headers=headers,
            )
            response.raise_for_status()
            data: dict[str, Any] = response.json()

        transcript: str = data.get("transcript", "") or data.get("text", "")
        if not transcript:
            raise TranscriptionError("Transcription service returned empty transcript")
        return transcript


# ---------------------------------------------------------------------------
# Heuristic speech metrics (Stage 1)
# ---------------------------------------------------------------------------


def compute_heuristic_metrics(transcript: str) -> dict[str, Any]:
    """Compute speech quality metrics heuristically from transcript text.

    Returns a dict with:
    - speaking_rate_wpm (float): estimated words-per-minute.
    - filler_word_count (int): occurrences of filler words.
    - long_pause_count (int): estimated pauses ("..." patterns).
    - transcription_completeness (float 0–1): fullness of the response.
    """
    words = transcript.split()
    word_count = len(words)

    # Filler-word count (lowercase, strip punctuation)
    filler_count = sum(
        1 for w in words if w.lower().strip(".,!?;:") in _FILLER_WORDS
    )

    # Estimated speaking rate (assume _ASSUMED_DURATION_SECONDS for the response)
    speaking_rate = (word_count * 60.0) / _ASSUMED_DURATION_SECONDS if word_count else 0.0

    # Long-pause estimate: count "..." occurrences in the transcript
    long_pause_count = transcript.count("...")

    # Transcription completeness: heuristic based on response length
    # Expect at least 30 words for a complete response
    completeness = min(1.0, word_count / 30.0) if word_count > 0 else 0.0

    return {
        "speaking_rate_wpm": speaking_rate,
        "filler_word_count": filler_count,
        "long_pause_count": long_pause_count,
        "transcription_completeness": completeness,
    }


# ---------------------------------------------------------------------------
# Full speech analysis (Stage 1 heuristic + Stage 2 LLM)
# ---------------------------------------------------------------------------


async def analyze_speech(
    db: AsyncSession,
    transcription_job_id: uuid.UUID,
    question_text: str,
) -> None:
    """Analyse a transcription job: heuristic metrics + LLM scoring.

    Safe to call as a background task — never raises.
    Respects SRS §12 anti-bias requirements in the LLM prompt.
    """
    tj_result = await db.execute(
        select(TranscriptionJob).where(TranscriptionJob.id == transcription_job_id)
    )
    job = tj_result.scalar_one_or_none()
    if job is None:
        logger.error("analyze_speech: TranscriptionJob %s not found", transcription_job_id)
        return

    transcript = job.transcript_text or ""

    # Stage 1: heuristic metrics (synchronous)
    metrics = compute_heuristic_metrics(transcript)
    job.speaking_rate_wpm = Decimal(str(round(metrics["speaking_rate_wpm"], 2)))
    job.filler_word_count = int(metrics["filler_word_count"])
    job.long_pause_count = int(metrics["long_pause_count"])
    job.transcription_completeness = Decimal(str(round(metrics["transcription_completeness"], 4)))
    job.speech_analysis_status = AsyncStatus.RUNNING
    await db.commit()

    # Stage 2: LLM scoring (may fail — always log and continue)
    settings = get_settings()
    llm = LLMService(settings)

    try:
        result: SpeechAnalysisResult = await llm.call(
            db,
            LLMOperationType.SPEECH_ANALYSIS,
            {
                "question_text": question_text,
                "transcript": transcript,
            },
            SpeechAnalysisResult,
        )
        job.clarity_score = Decimal(str(round(result.clarity_score, 2)))
        job.relevance_score = Decimal(str(round(result.relevance_score, 2)))
        job.speech_feedback = result.speech_feedback
        job.speech_analysis_status = AsyncStatus.SUCCEEDED
        job.speech_analysed_at = datetime.now(UTC)
        job.speech_analysis_model_version = settings.LLM_MODEL
        logger.info(
            "Speech analysis (LLM) succeeded for transcription_job_id=%s",
            transcription_job_id,
        )

    except (LLMError, Exception) as exc:
        logger.warning(
            "Speech LLM analysis failed for transcription_job_id=%s: %s",
            transcription_job_id,
            exc,
        )
        job.speech_analysis_status = AsyncStatus.FAILED

    await db.commit()
