"""SynthesisStep — Phase B: single LLM call to build a unified candidate profile.

NOT an AgentRunner — single direct LLM call via adapter.complete().

Scoring formula (non-negotiable, computed in Python — never delegated to LLM):
    overall_weighted_score = technical_score * 0.98 + communication_score * 0.02

Writes to: report_payload["candidate_profile"] on InterviewReport.
"""

import logging
import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import async_session_factory
from app.models.ai import LLMRun
from app.models.enums import AsyncStatus, LLMOperationType
from app.models.report import InterviewReport
from app.services.llm import _PROVIDER_DEFAULTS, LLMError, _parse_output, create_llm_adapter
from app.services.prompts import get_or_create_template

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Output schemas
# ---------------------------------------------------------------------------

class _SynthesisLLMOutput(BaseModel):
    """Qualitative synthesis output — scores are computed in Python, not by the LLM."""
    primary_strengths: list[str] = []
    primary_gaps: list[str] = []
    overall_assessment: str = ""


class CandidateProfile(BaseModel):
    """Full candidate profile with Python-computed scoring formula."""
    overall_weighted_score: float  # technical*0.98 + communication*0.02
    technical_score: float
    communication_score: float
    behavioural_score: float
    primary_strengths: list[str]
    primary_gaps: list[str]
    overall_assessment: str


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_synthesis_step(attempt_id: str) -> None:
    """Run synthesis step with its own DB session. Idempotent."""
    async with async_session_factory() as db:
        # Idempotency check
        report = (
            await db.execute(
                select(InterviewReport).where(
                    InterviewReport.interview_attempt_id == attempt_id
                )
            )
        ).scalar_one_or_none()

        if report is None:
            raise RuntimeError(
                f"SynthesisStep: no report found for attempt {attempt_id} — "
                "cannot synthesise without a report row"
            )

        payload = report.report_payload or {}
        if "candidate_profile" in payload:
            logger.info(
                "SynthesisStep: already complete for attempt %s, skipping", attempt_id
            )
            return

        await _run(db, attempt_id, report, payload)


async def _run(
    db: AsyncSession,
    attempt_id: str,
    report: InterviewReport,
    payload: dict[str, Any],
) -> None:
    """Core synthesis — reads Phase A outputs, calls LLM, writes candidate_profile."""
    settings = get_settings()
    adapter = create_llm_adapter(settings)

    # Read Phase A outputs; treat missing as insufficient_evidence
    tech: dict[str, Any] = payload.get("technical_analysis") or {}
    exp: dict[str, Any] = payload.get("experience_analysis") or {}
    comm: dict[str, Any] = payload.get("communication_analysis") or {}

    # -------------------------------------------------------------------------
    # SCORING FORMULA — computed in Python, NEVER delegated to the LLM.
    # Formula: Overall = (Technical × 0.98) + (Communication × 0.02)
    # Behavioural is reported independently and does not enter this formula.
    # -------------------------------------------------------------------------
    technical_score: float = float(tech.get("overall_score") or 0.0)
    communication_score: float = float(comm.get("overall_score") or 0.0)
    behavioural_score: float = float(exp.get("overall_score") or 0.0)
    overall_weighted_score: float = technical_score * 0.98 + communication_score * 0.02

    # Build Phase A summary for the LLM (qualitative only — no raw scores)
    tech_dims = tech.get("dimensions", [])
    exp_dims = exp.get("dimensions", [])
    comm_dims = comm.get("dimensions", [])
    tech_notes = tech.get("notes", "")
    exp_notes = exp.get("notes", "")
    comm_speech = comm.get("speech_feedback_summary", "")

    system_prompt = (
        "You are a senior technical interviewer synthesising a candidate's overall performance. "
        "You have received dimension-level analysis from three separate specialists: "
        "technical, behavioural/experience, and communication. "
        "Identify the 3-5 most significant strengths and 3-5 most critical gaps. "
        "Write a 2-3 sentence overall_assessment that a hiring manager could read in 10 seconds. "
        "Be specific — reference dimension codes or patterns from the analysis. "
        "Return valid JSON only."
    )
    user_prompt = (
        f"Synthesise the overall candidate profile for attempt {attempt_id}.\n\n"
        f"Technical analysis (dimensions): {tech_dims}\n"
        f"Technical notes: {tech_notes}\n"
        f"Technical insufficient_evidence: {tech.get('insufficient_evidence', False)}\n\n"
        f"Behavioural/experience analysis (dimensions): {exp_dims}\n"
        f"Behavioural notes: {exp_notes}\n"
        f"Behavioural insufficient_evidence: {exp.get('insufficient_evidence', False)}\n\n"
        f"Communication analysis (dimensions): {comm_dims}\n"
        f"Communication speech feedback: {comm_speech}\n"
        f"Communication insufficient_evidence: {comm.get('insufficient_evidence', False)}\n\n"
        "Return JSON:\n"
        "{\n"
        '  "primary_strengths": [str],\n'
        '  "primary_gaps": [str],\n'
        '  "overall_assessment": str\n'
        "}"
    )

    template = await get_or_create_template(db, LLMOperationType.REPORT_GENERATION)
    llm_run = LLMRun(
        id=str(uuid.uuid4()),
        prompt_template_id=template.id,
        operation_type=LLMOperationType.REPORT_GENERATION,
        interview_attempt_id=attempt_id,
        agent_type="SynthesisStep",
        run_status=AsyncStatus.RUNNING,
    )
    db.add(llm_run)
    await db.flush()

    model = settings.LLM_MODEL or _PROVIDER_DEFAULTS[settings.LLM_PROVIDER.lower()].default_model

    try:
        result_text, _usage = await adapter.complete(
            system_prompt, user_prompt, model, settings.LLM_MAX_TOKENS, settings.LLM_TEMPERATURE
        )
        llm_output = _parse_output(result_text, _SynthesisLLMOutput)
        llm_run.run_status = AsyncStatus.SUCCEEDED
    except LLMError as exc:
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_message = str(exc)
        await db.commit()
        logger.error("SynthesisStep failed for attempt %s: %s", attempt_id, exc)
        raise

    # Build the full CandidateProfile — scores are Python-computed, never from LLM
    profile = CandidateProfile(
        overall_weighted_score=overall_weighted_score,
        technical_score=technical_score,
        communication_score=communication_score,
        behavioural_score=behavioural_score,
        primary_strengths=llm_output.primary_strengths,
        primary_gaps=llm_output.primary_gaps,
        overall_assessment=llm_output.overall_assessment,
    )

    new_payload = dict(payload)
    new_payload["candidate_profile"] = profile.model_dump()
    report.report_payload = new_payload

    await db.commit()
    logger.info("SynthesisStep completed for attempt %s", attempt_id)
