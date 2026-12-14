"""Resume extraction pipeline (Phase 9.3).

Calls LLMService with RESUME_EXTRACTION operation and updates the
StudentProfile with structured resume data. Designed to be triggered as a
FastAPI background task after a file upload.
"""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.enums import LLMOperationType, ResumeExtractionStatus
from app.models.identity import StudentProfile
from app.schemas.ai import ResumeExtractionResult
from app.services.llm import LLMError, LLMService

logger = logging.getLogger(__name__)


async def extract_resume(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
    file_text: str,
) -> None:
    """Extract structured resume data for a student profile using LLM.

    State machine: PENDING → RUNNING → SUCCEEDED / FAILED.

    This function is safe to call as a FastAPI BackgroundTask — it never
    raises, logging any unexpected failures instead.
    """
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.id == student_profile_id)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        logger.error("extract_resume: StudentProfile %s not found", student_profile_id)
        return

    # Transition to RUNNING
    profile.resume_extraction_status = ResumeExtractionStatus.RUNNING
    profile.resume_extraction_revision = (profile.resume_extraction_revision or 0) + 1
    await db.commit()

    settings = get_settings()
    llm = LLMService(settings)

    try:
        extraction: ResumeExtractionResult = await llm.call(
            db,
            LLMOperationType.RESUME_EXTRACTION,
            {"resume_text": file_text},
            ResumeExtractionResult,
            student_profile_id=student_profile_id,
        )

        profile.resume_data = extraction.model_dump()
        profile.resume_extraction_status = ResumeExtractionStatus.SUCCEEDED
        profile.resume_extracted_at = datetime.now(UTC)
        profile.resume_extraction_provider = "deepseek"
        profile.resume_extraction_model_version = settings.LLM_MODEL
        profile.resume_extraction_error = None
        logger.info(
            "Resume extraction succeeded for student_profile_id=%s", student_profile_id
        )

    except (LLMError, Exception) as exc:
        logger.error(
            "Resume extraction failed for student_profile_id=%s: %s",
            student_profile_id,
            exc,
        )
        profile.resume_extraction_status = ResumeExtractionStatus.FAILED
        profile.resume_extraction_error = str(exc)

    await db.commit()
