"""Resume extraction pipeline (Phase 9.3 — deterministic PDF parser).

Parses PDF bytes with the OpenResume-style deterministic parser and updates
the StudentProfile with structured resume data.  Designed to be triggered as
a FastAPI background task after a file upload.

No LLM calls are made.  The parser runs in a thread pool via asyncio.to_thread
to avoid blocking the event loop.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.models.enums import ResumeExtractionStatus
from app.models.identity import StudentProfile
from app.services.resume_parser import parse_resume_pdf

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def extract_resume(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
    pdf_bytes: bytes,
) -> None:
    """Extract structured resume data for a student profile from PDF bytes.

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

    try:
        result_dict = await asyncio.to_thread(parse_resume_pdf, pdf_bytes)

        profile.resume_data = result_dict
        profile.resume_extraction_status = ResumeExtractionStatus.SUCCEEDED
        profile.resume_extracted_at = datetime.now(UTC)
        profile.resume_extraction_provider = "openresume-parser"
        profile.resume_extraction_model_version = "1.0"
        profile.resume_extraction_error = None
        logger.info(
            "Resume extraction succeeded for student_profile_id=%s", student_profile_id
        )

    except Exception as exc:
        logger.error(
            "Resume extraction failed for student_profile_id=%s: %s",
            student_profile_id,
            exc,
        )
        profile.resume_extraction_status = ResumeExtractionStatus.FAILED
        profile.resume_extraction_error = str(exc)

    await db.commit()
