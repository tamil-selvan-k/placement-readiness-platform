"""CommunicationAnalysisAgent — Phase A: score communication quality using speech metrics.

Writes to:
  - EvaluationResult (EvaluationType.COMMUNICATION) + EvaluationDimensionResult rows
  - report_payload["communication_analysis"] on InterviewReport
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import async_session_factory
from app.models.ai import LLMRun, TranscriptionJob
from app.models.enums import (
    AsyncStatus,
    EvaluationStatus,
    EvaluationType,
    LLMOperationType,
    ReportSnapshotStatus,
    ReportStatus,
    RubricStatus,
)
from app.models.evaluation import EvaluationDimensionResult, EvaluationResult
from app.models.interview import CandidateResponse, InterviewAttempt, InterviewQuestion
from app.models.interview_config import EvaluationRubric
from app.models.report import InterviewReport
from app.services.agent import AgentRunner, ToolDefinition
from app.services.llm import _PROVIDER_DEFAULTS, LLMError, create_llm_adapter
from app.services.prompts import get_or_create_template

logger = logging.getLogger(__name__)

_MAX_TURNS = 5


# ---------------------------------------------------------------------------
# Output schemas
# ---------------------------------------------------------------------------

class DimensionScore(BaseModel):
    dimension_code: str
    score: float  # 0-100
    confidence: float  # 0-1
    rationale: str
    evidence_response_ids: list[str] = []


class CommunicationAnalysisOutput(BaseModel):
    dimensions: list[DimensionScore] = []
    overall_score: float = 0.0
    speech_feedback_summary: str = ""
    insufficient_evidence: bool = False


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _make_tools(db: AsyncSession, attempt_id: str) -> list[ToolDefinition]:

    async def get_transcripts() -> list[dict[str, Any]]:
        q = (
            select(TranscriptionJob, CandidateResponse)
            .join(
                CandidateResponse,
                CandidateResponse.id == TranscriptionJob.candidate_response_id,
            )
            .join(
                InterviewQuestion,
                InterviewQuestion.id == CandidateResponse.interview_question_id,
            )
            .where(InterviewQuestion.interview_attempt_id == attempt_id)
        )
        rows = (await db.execute(q)).all()
        return [
            {
                "response_id": str(resp.id),
                "transcript_text": job.transcript_text or "",
                "speaking_rate_wpm": float(job.speaking_rate_wpm) if job.speaking_rate_wpm else None,
                "filler_word_count": job.filler_word_count,
                "long_pause_count": job.long_pause_count,
                "clarity_score": float(job.clarity_score) if job.clarity_score else None,
                "relevance_score": float(job.relevance_score) if job.relevance_score else None,
            }
            for job, resp in rows
        ]

    return [
        ToolDefinition(
            name="get_transcripts",
            description=(
                "Fetch speech transcripts with metrics (speaking_rate_wpm, "
                "filler_word_count, long_pause_count, clarity_score, relevance_score) "
                "for all voice responses in this interview."
            ),
            parameters_schema={"type": "object", "properties": {}},
            fn=get_transcripts,
        ),
    ]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_communication_analysis(attempt_id: str) -> None:
    """Run CommunicationAnalysisAgent with its own DB session. Idempotent."""
    async with async_session_factory() as db:
        # Idempotency check
        report = (
            await db.execute(
                select(InterviewReport).where(
                    InterviewReport.interview_attempt_id == attempt_id
                )
            )
        ).scalar_one_or_none()

        if (
            report is not None
            and report.report_payload
            and "communication_analysis" in report.report_payload
        ):
            logger.info(
                "CommunicationAnalysisAgent: already complete for attempt %s, skipping",
                attempt_id,
            )
            return

        await _run(db, attempt_id, report)


async def _run(
    db: AsyncSession, attempt_id: str, report: InterviewReport | None
) -> None:
    """Core implementation — always called with an open session."""
    settings = get_settings()
    adapter = create_llm_adapter(settings)

    attempt = await db.get(InterviewAttempt, attempt_id)
    if attempt is None:
        logger.error("CommunicationAnalysisAgent: attempt %s not found", attempt_id)
        return

    # Rubric resolution
    rubric_snapshot: dict[str, Any] = attempt.resolved_configuration_snapshot or {}
    rubric_id: str | None = rubric_snapshot.get("rubric_id")
    rubric: EvaluationRubric | None = None

    if rubric_id:
        rubric = await db.get(EvaluationRubric, rubric_id)

    if rubric is None:
        result = await db.execute(
            select(EvaluationRubric)
            .where(EvaluationRubric.rubric_status == RubricStatus.PUBLISHED)
            .order_by(EvaluationRubric.created_at.desc())
            .limit(1)
        )
        rubric = result.scalar_one_or_none()
        if rubric is not None:
            rubric_id = str(rubric.id)

    # Ensure report stub exists
    if report is None:
        report = InterviewReport(
            id=str(uuid.uuid4()),
            interview_attempt_id=attempt_id,
            report_status=ReportStatus.GENERATING,
            snapshot_status=ReportSnapshotStatus.DRAFT,
            version_number=1,
        )
        db.add(report)
        await db.flush()

    system_prompt = (
        "You are a communication coach evaluating interview performance. "
        "Assess communication quality using speech metrics and transcript content. "
        "IMPORTANT: Do not penalise for accent, voice characteristics, or speech patterns "
        "that may reflect cultural or linguistic background. Focus exclusively on content "
        "clarity, logical structure, relevance, and delivery metrics. "
        "Return a JSON object matching the CommunicationAnalysisOutput schema."
    )
    user_prompt = (
        f"Analyse communication quality for interview attempt {attempt_id}.\n\n"
        "Steps:\n"
        "1. Call get_transcripts to read all voice response transcripts with speech metrics.\n\n"
        "Return JSON:\n"
        "{\n"
        '  "dimensions": [{"dimension_code": str, "score": float 0-100, '
        '"confidence": float 0-1, "rationale": str, '
        '"evidence_response_ids": [str]}],\n'
        '  "overall_score": float 0-100,\n'
        '  "speech_feedback_summary": str,\n'
        '  "insufficient_evidence": bool\n'
        "}"
    )

    template = await get_or_create_template(db, LLMOperationType.EVALUATION)
    llm_run = LLMRun(
        id=str(uuid.uuid4()),
        prompt_template_id=template.id,
        operation_type=LLMOperationType.EVALUATION,
        interview_attempt_id=attempt_id,
        agent_type="CommunicationAnalysisAgent",
        run_status=AsyncStatus.RUNNING,
    )
    db.add(llm_run)
    await db.flush()

    model = settings.LLM_MODEL or _PROVIDER_DEFAULTS[settings.LLM_PROVIDER.lower()].default_model
    runner = AgentRunner(
        db=db,
        adapter=adapter,
        tools=_make_tools(db, attempt_id),
        llm_run_id=llm_run.id,
        model=model,
        max_tokens=settings.LLM_MAX_TOKENS,
        temperature=settings.LLM_TEMPERATURE,
        max_turns=_MAX_TURNS,
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    try:
        output: CommunicationAnalysisOutput = await runner.run(
            messages, CommunicationAnalysisOutput
        )
        llm_run.run_status = AsyncStatus.SUCCEEDED
    except LLMError as exc:
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_message = str(exc)
        from app.services.agents import merge_report_payload

        await merge_report_payload(
            db, attempt_id, "communication_analysis",
            CommunicationAnalysisOutput(insufficient_evidence=True).model_dump(),
        )
        logger.error("CommunicationAnalysisAgent failed for attempt %s: %s", attempt_id, exc)
        return

    await db.flush()

    # Write EvaluationResult (COMMUNICATION)
    status = (
        EvaluationStatus.INSUFFICIENT_EVIDENCE
        if output.insufficient_evidence
        else EvaluationStatus.COMPLETED
    )
    total_score: float | None = output.overall_score if not output.insufficient_evidence else None
    avg_confidence: float | None = None
    if output.dimensions and not output.insufficient_evidence:
        avg_confidence = sum(d.confidence for d in output.dimensions) / len(output.dimensions)

    from sqlalchemy.exc import IntegrityError  # noqa: PLC0415
    try:
        eval_result = EvaluationResult(
            id=str(uuid.uuid4()),
            interview_attempt_id=attempt_id,
            evaluation_type=EvaluationType.COMMUNICATION,
            evaluation_rubric_id=rubric_id,
            revision_number=1,
            score=total_score,
            evaluation_status=status,
            confidence=avg_confidence,
            evaluated_at=datetime.now(UTC),
            rubric_revision_number=1,
            rubric_snapshot=rubric.dimensions if rubric else [],
        )
        db.add(eval_result)
        await db.flush()
    except IntegrityError:
        await db.rollback()
        logger.info(
            "CommunicationAnalysisAgent: EvaluationResult already exists for attempt %s, "
            "skipping DB write but updating payload",
            attempt_id,
        )
    else:
        for dim in output.dimensions:
            dim_result = EvaluationDimensionResult(
                id=str(uuid.uuid4()),
                evaluation_result_id=eval_result.id,
                score=dim.score,
                max_score=100.0,
                confidence=dim.confidence,
                evaluation_status=EvaluationStatus.COMPLETED,
                rationale=dim.rationale,
                dimension_code_snapshot=dim.dimension_code,
            )
            db.add(dim_result)
            await db.flush()

    # Write to report_payload regardless of IntegrityError path — use atomic JSONB merge
    from app.services.agents import merge_report_payload

    await merge_report_payload(db, attempt_id, "communication_analysis", output.model_dump())
    logger.info("CommunicationAnalysisAgent completed for attempt %s", attempt_id)
