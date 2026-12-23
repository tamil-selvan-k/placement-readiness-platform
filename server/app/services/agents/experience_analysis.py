"""ExperienceAnalysisAgent — Phase A: assess behavioural competencies and experience quality.

Writes to:
  - EvaluationResult (EvaluationType.BEHAVIOURAL) + EvaluationDimensionResult rows
  - report_payload["experience_analysis"] on InterviewReport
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
from app.models.ai import LLMRun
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

_MAX_TURNS = 6


# ---------------------------------------------------------------------------
# Output schemas
# ---------------------------------------------------------------------------

class DimensionScore(BaseModel):
    dimension_code: str
    score: float  # 0-100
    confidence: float  # 0-1
    rationale: str
    evidence_response_ids: list[str] = []


class ExperienceAnalysisOutput(BaseModel):
    dimensions: list[DimensionScore] = []
    overall_score: float = 0.0
    insufficient_evidence: bool = False
    notes: str = ""


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _make_tools(db: AsyncSession, attempt_id: str) -> list[ToolDefinition]:

    async def get_behavioural_responses() -> list[dict[str, Any]]:
        q = (
            select(InterviewQuestion, CandidateResponse)
            .join(
                CandidateResponse,
                CandidateResponse.interview_question_id == InterviewQuestion.id,
                isouter=True,
            )
            .where(InterviewQuestion.interview_attempt_id == attempt_id)
            .where(
                InterviewQuestion.section_code.in_(["BEHAVIOURAL", "INTRODUCTION"])
            )
        )
        rows = (await db.execute(q)).all()
        return [
            {
                "question_id": str(iq.id),
                "question_text": iq.question_text_snapshot or "",
                "section_code": iq.section_code or "",
                "response_text": resp.response_text if resp else None,
                "response_id": str(resp.id) if resp else None,
            }
            for iq, resp in rows
        ]

    async def get_resume_data() -> dict[str, Any]:
        """Return resume/profile data if available; empty dict otherwise."""
        attempt = await db.get(InterviewAttempt, attempt_id)
        if attempt is None:
            return {}

        # Candidate context snapshot may contain resume summary
        ctx = attempt.candidate_context_snapshot or {}
        resume_summary = ctx.get("resume_summary") or ctx.get("skills") or {}

        return {
            "total_experience_years": ctx.get("total_experience_years"),
            "skills": ctx.get("skills", []),
            "work_history_summary": ctx.get("work_history_summary", ""),
            "resume_summary": resume_summary,
        }

    return [
        ToolDefinition(
            name="get_behavioural_responses",
            description=(
                "Fetch Q&A pairs for BEHAVIOURAL and INTRODUCTION sections "
                "of this interview."
            ),
            parameters_schema={"type": "object", "properties": {}},
            fn=get_behavioural_responses,
        ),
        ToolDefinition(
            name="get_resume_data",
            description=(
                "Get candidate's resume/experience data: total_experience_years, "
                "skills, work_history_summary. Returns empty dict if unavailable."
            ),
            parameters_schema={"type": "object", "properties": {}},
            fn=get_resume_data,
        ),
    ]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_experience_analysis(attempt_id: str) -> None:
    """Run ExperienceAnalysisAgent with its own DB session. Idempotent."""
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
            and "experience_analysis" in report.report_payload
        ):
            logger.info(
                "ExperienceAnalysisAgent: already complete for attempt %s, skipping",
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
        logger.error("ExperienceAnalysisAgent: attempt %s not found", attempt_id)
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
        "You are a behavioural interviewer evaluator. "
        "Assess the candidate's behavioural competencies, communication of past experience, "
        "and professional qualities. Focus ONLY on BEHAVIOURAL and INTRODUCTION sections. "
        "Look for STAR method quality, self-awareness, ownership, and growth mindset. "
        "Return a JSON object matching the ExperienceAnalysisOutput schema."
    )
    user_prompt = (
        f"Analyse behavioural performance for interview attempt {attempt_id}.\n\n"
        "Steps:\n"
        "1. Call get_behavioural_responses to read Q&A pairs.\n"
        "2. Call get_resume_data to understand the candidate's background.\n\n"
        "Return JSON:\n"
        "{\n"
        '  "dimensions": [{"dimension_code": str, "score": float 0-100, '
        '"confidence": float 0-1, "rationale": str, '
        '"evidence_response_ids": [str]}],\n'
        '  "overall_score": float 0-100,\n'
        '  "insufficient_evidence": bool,\n'
        '  "notes": str\n'
        "}"
    )

    template = await get_or_create_template(db, LLMOperationType.EVALUATION)
    llm_run = LLMRun(
        id=str(uuid.uuid4()),
        prompt_template_id=template.id,
        operation_type=LLMOperationType.EVALUATION,
        interview_attempt_id=attempt_id,
        agent_type="ExperienceAnalysisAgent",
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
        output: ExperienceAnalysisOutput = await runner.run(messages, ExperienceAnalysisOutput)
        llm_run.run_status = AsyncStatus.SUCCEEDED
    except LLMError as exc:
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_message = str(exc)
        from app.services.agents import merge_report_payload

        await merge_report_payload(
            db, attempt_id, "experience_analysis",
            ExperienceAnalysisOutput(insufficient_evidence=True, notes=str(exc)).model_dump(),
        )
        logger.error("ExperienceAnalysisAgent failed for attempt %s: %s", attempt_id, exc)
        return

    await db.flush()

    # Write EvaluationResult (BEHAVIOURAL)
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
            evaluation_type=EvaluationType.BEHAVIOURAL,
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
            "ExperienceAnalysisAgent: EvaluationResult already exists for attempt %s, "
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
    # to avoid lost-update race with other Phase A agents running in parallel.
    from app.services.agents import merge_report_payload

    await merge_report_payload(db, attempt_id, "experience_analysis", output.model_dump())
    logger.info("ExperienceAnalysisAgent completed for attempt %s", attempt_id)
