"""TechnicalAnalysisAgent — Phase A: score technical knowledge from Q&A and coding.

Writes to:
  - EvaluationResult + EvaluationDimensionResult + EvaluationEvidence rows
  - report_payload["technical_analysis"] on InterviewReport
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
    EvidenceType,
    LLMOperationType,
    ReportSnapshotStatus,
    ReportStatus,
    RubricStatus,
)
from app.models.evaluation import (
    EvaluationDimensionResult,
    EvaluationEvidence,
    EvaluationResult,
)
from app.models.interview import (
    CandidateResponse,
    CodingExecutionResult,
    CodingSubmission,
    InterviewAttempt,
    InterviewQuestion,
)
from app.models.interview_config import EvaluationRubric
from app.models.report import InterviewReport
from app.services.agent import AgentRunner, ToolDefinition
from app.services.llm import _PROVIDER_DEFAULTS, LLMError, create_llm_adapter
from app.services.prompts import get_or_create_template

logger = logging.getLogger(__name__)

_MAX_TURNS = 8


# ---------------------------------------------------------------------------
# Output schemas
# ---------------------------------------------------------------------------

class DimensionScore(BaseModel):
    dimension_code: str
    score: float  # 0-100
    confidence: float  # 0-1
    rationale: str
    evidence_response_ids: list[str] = []


class TechnicalAnalysisOutput(BaseModel):
    dimensions: list[DimensionScore] = []
    overall_score: float = 0.0
    insufficient_evidence: bool = False
    notes: str = ""


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _make_tools(db: AsyncSession, attempt_id: str) -> list[ToolDefinition]:

    async def get_technical_responses() -> list[dict[str, Any]]:
        q = (
            select(InterviewQuestion, CandidateResponse)
            .join(
                CandidateResponse,
                CandidateResponse.interview_question_id == InterviewQuestion.id,
                isouter=True,
            )
            .where(InterviewQuestion.interview_attempt_id == attempt_id)
            .where(
                InterviewQuestion.section_code.in_(
                    ["TECHNICAL", "CODING", "SYSTEM_DESIGN", "PROJECT"]
                )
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

    async def get_coding_results() -> list[dict[str, Any]]:
        q = (
            select(CodingSubmission, CodingExecutionResult)
            .join(
                CodingExecutionResult,
                CodingExecutionResult.coding_submission_id == CodingSubmission.id,
                isouter=True,
            )
            .join(
                InterviewQuestion,
                InterviewQuestion.id == CodingSubmission.interview_question_id,
            )
            .where(InterviewQuestion.interview_attempt_id == attempt_id)
        )
        rows = (await db.execute(q)).all()
        return [
            {
                "submission_id": str(sub.id),
                "language": sub.programming_language or "",
                "submission_status": str(sub.submission_status),
                "execution_status": str(exec_res.execution_status) if exec_res else None,
                "test_cases_passed": exec_res.passed_test_cases if exec_res else None,
                "test_cases_total": exec_res.total_test_cases if exec_res else None,
            }
            for sub, exec_res in rows
        ]

    async def get_question_bank_items() -> list[dict[str, Any]]:
        q = select(InterviewQuestion).where(
            InterviewQuestion.interview_attempt_id == attempt_id,
            InterviewQuestion.section_code.in_(
                ["TECHNICAL", "CODING", "SYSTEM_DESIGN", "PROJECT"]
            ),
        )
        rows = (await db.execute(q)).scalars().all()
        return [
            {
                "question_text": iq.question_text_snapshot or "",
                "expected_answer_summary": "",
                "difficulty": str(iq.difficulty_level),
            }
            for iq in rows
        ]

    return [
        ToolDefinition(
            name="get_technical_responses",
            description=(
                "Fetch Q&A pairs for TECHNICAL, CODING, SYSTEM_DESIGN, and PROJECT "
                "sections of this interview."
            ),
            parameters_schema={"type": "object", "properties": {}},
            fn=get_technical_responses,
        ),
        ToolDefinition(
            name="get_coding_results",
            description="Fetch coding submission execution results for this interview.",
            parameters_schema={"type": "object", "properties": {}},
            fn=get_coding_results,
        ),
        ToolDefinition(
            name="get_question_bank_items",
            description=(
                "Fetch question bank metadata (expected answer, difficulty) for "
                "technical questions in this interview."
            ),
            parameters_schema={"type": "object", "properties": {}},
            fn=get_question_bank_items,
        ),
    ]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_technical_analysis(attempt_id: str) -> None:
    """Run TechnicalAnalysisAgent with its own DB session. Idempotent."""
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
            and "technical_analysis" in report.report_payload
        ):
            logger.info(
                "TechnicalAnalysisAgent: already complete for attempt %s, skipping",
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
        logger.error("TechnicalAnalysisAgent: attempt %s not found", attempt_id)
        return

    # Rubric resolution: config_snapshot → any published rubric → None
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
        "You are a technical interviewer evaluator. "
        "Score the candidate's technical knowledge using the provided tools. "
        "Focus ONLY on technical competencies: data structures, algorithms, "
        "system design, coding quality, and project knowledge. "
        "Be objective, evidence-based, and specific about what responses revealed each score. "
        "Return a JSON object matching the TechnicalAnalysisOutput schema."
    )
    user_prompt = (
        f"Analyse technical performance for interview attempt {attempt_id}.\n\n"
        "Steps:\n"
        "1. Call get_technical_responses to read Q&A pairs.\n"
        "2. Call get_coding_results to check code execution results.\n"
        "3. Call get_question_bank_items to compare against expected answers.\n\n"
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
        agent_type="TechnicalAnalysisAgent",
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
        output: TechnicalAnalysisOutput = await runner.run(messages, TechnicalAnalysisOutput)
        llm_run.run_status = AsyncStatus.SUCCEEDED
    except LLMError as exc:
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_message = str(exc)
        # Write insufficient_evidence to payload so synthesis has data
        payload = dict(report.report_payload or {})
        payload["technical_analysis"] = TechnicalAnalysisOutput(
            insufficient_evidence=True, notes=str(exc)
        ).model_dump()
        report.report_payload = payload
        await db.commit()
        logger.error("TechnicalAnalysisAgent failed for attempt %s: %s", attempt_id, exc)
        return

    await db.flush()

    # Write EvaluationResult + EvaluationDimensionResult rows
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
            evaluation_type=EvaluationType.TECHNICAL,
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
        # Concurrent worker already wrote this EvaluationResult — skip to payload write.
        await db.rollback()
        logger.info(
            "TechnicalAnalysisAgent: EvaluationResult already exists for attempt %s, "
            "skipping DB write but updating payload",
            attempt_id,
        )
        await _write_payload_only(db, attempt_id, report, output)
        return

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

        for resp_id in dim.evidence_response_ids:
            evidence = EvaluationEvidence(
                id=str(uuid.uuid4()),
                evaluation_dimension_result_id=dim_result.id,
                candidate_response_id=resp_id,
                evidence_type=EvidenceType.CANDIDATE_RESPONSE,
            )
            db.add(evidence)

    # Write to report_payload
    await _write_payload_only(db, attempt_id, report, output)


async def _write_payload_only(
    db: AsyncSession,
    attempt_id: str,
    report: InterviewReport | None,
    output: TechnicalAnalysisOutput,
) -> None:
    """Write output to report_payload (used both on normal path and IntegrityError skip)."""
    if report is None:
        return
    payload = dict(report.report_payload or {})
    payload["technical_analysis"] = output.model_dump()
    report.report_payload = payload
    await db.commit()
    logger.info("TechnicalAnalysisAgent completed for attempt %s", attempt_id)
