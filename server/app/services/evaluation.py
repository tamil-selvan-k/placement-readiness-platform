"""Phase 10 — EvaluationAgent: post-interview scoring pipeline."""

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.ai import LLMRun
from app.models.enums import (
    AsyncStatus,
    EvaluationStatus,
    EvaluationType,
    EvidenceType,
    LLMOperationType,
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
from app.services.agent import AgentRunner, ToolDefinition
from app.services.llm import _PROVIDER_DEFAULTS, LLMError, create_llm_adapter
from app.services.prompts import get_or_create_template

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Rubric dimension sanitizer (prevents LLM prompt injection from DB-stored rubric data)
# ---------------------------------------------------------------------------

class RubricDimensionItem(BaseModel):
    """Validated, sanitized rubric dimension — safe for embedding in LLM prompts."""

    dimension_code: str
    name: str
    max_score: float
    description: str = ""

    @field_validator("dimension_code", "name", "description", mode="before")
    @classmethod
    def _truncate(cls, v: object) -> str:
        return str(v)[:500] if v is not None else ""


def _sanitize_rubric_dimensions(raw_dimensions: list[Any]) -> list[dict[str, Any]]:
    """Validate and sanitise raw rubric dimension objects before prompt embedding.

    Malformed or oversized items are silently dropped.  Only the validated,
    truncated fields are included — raw JSON is never embedded verbatim.
    """
    result: list[dict[str, Any]] = []
    for item in raw_dimensions:
        if not isinstance(item, dict):
            continue
        try:
            dim = RubricDimensionItem.model_validate(item)
            result.append({
                "dimension_code": dim.dimension_code,
                "name": dim.name,
                "max_score": dim.max_score,
                "description": dim.description,
            })
        except Exception:
            continue
    return result


# ---------------------------------------------------------------------------
# Pydantic output schemas
# ---------------------------------------------------------------------------

class DimensionScore(BaseModel):
    dimension_code: str
    score: float
    confidence: float
    rationale: str
    evidence_response_ids: list[str] = []


class EvalAgentOutput(BaseModel):
    technical: list[DimensionScore] = []
    communication: list[DimensionScore] = []
    behavioural: list[DimensionScore] = []
    overall_notes: str = ""
    technical_insufficient: bool = False
    communication_insufficient: bool = False
    behavioural_insufficient: bool = False


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _make_tools(db: AsyncSession, attempt_id: str) -> list[ToolDefinition]:

    async def get_responses(section_type: str | None = None) -> list[dict[str, Any]]:
        q = (
            select(InterviewQuestion, CandidateResponse)
            .join(
                CandidateResponse,
                CandidateResponse.interview_question_id == InterviewQuestion.id,
                isouter=True,
            )
            .where(InterviewQuestion.interview_attempt_id == attempt_id)
        )
        if section_type:
            q = q.where(InterviewQuestion.section_code == section_type)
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

    async def get_transcripts() -> list[dict[str, Any]]:
        from app.models.ai import TranscriptionJob

        q = (
            select(TranscriptionJob, CandidateResponse)
            .join(CandidateResponse, CandidateResponse.id == TranscriptionJob.candidate_response_id)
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
            name="get_responses",
            description=(
                "Fetch candidate Q&A pairs for this interview. "
                "Optionally filter by section_type."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "section_type": {
                        "anyOf": [
                            {
                                "type": "string",
                                "enum": [
                                    "TECHNICAL",
                                    "BEHAVIOURAL",
                                    "CODING",
                                    "INTRODUCTION",
                                    "PROJECT",
                                    "SYSTEM_DESIGN",
                                ],
                            },
                            {"type": "null"},
                        ],
                        "description": "Optional section filter (omit or null for all sections)",
                    },
                },
            },
            fn=get_responses,
        ),
        ToolDefinition(
            name="get_coding_results",
            description="Fetch coding submission results for this interview.",
            parameters_schema={"type": "object", "properties": {}},
            fn=get_coding_results,
        ),
        ToolDefinition(
            name="get_transcripts",
            description="Fetch speech transcripts and metrics for all voice responses.",
            parameters_schema={"type": "object", "properties": {}},
            fn=get_transcripts,
        ),
    ]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_evaluation(db: AsyncSession, attempt_id: str) -> None:
    """Delegate to new Phase A agents (backward-compat wrapper).

    The 4-agent pipeline replaces the single EvaluationAgent.  This function
    preserves the original signature so existing callers (tests, scripts) work
    unchanged.  The ``db`` session parameter is accepted but unused — each
    agent opens its own session for safe asyncio parallelism.
    """
    import asyncio  # noqa: PLC0415

    from app.services.agents.communication_analysis import (  # noqa: PLC0415
        run_communication_analysis,
    )
    from app.services.agents.experience_analysis import (  # noqa: PLC0415
        run_experience_analysis,
    )
    from app.services.agents.technical_analysis import (  # noqa: PLC0415
        run_technical_analysis,
    )

    await asyncio.gather(
        run_technical_analysis(attempt_id),
        run_experience_analysis(attempt_id),
        run_communication_analysis(attempt_id),
    )


async def _run_evaluation_legacy(db: AsyncSession, attempt_id: str) -> None:
    """Original single-agent evaluation (retained for reference only — not called)."""
    settings = get_settings()
    adapter = create_llm_adapter(settings)

    attempt = await db.get(InterviewAttempt, attempt_id)
    if attempt is None:
        logger.error("run_evaluation: attempt %s not found", attempt_id)
        return

    # Rubric resolution: config_snapshot → job-role rubric → any published rubric → None
    rubric_snapshot = attempt.resolved_configuration_snapshot or {}
    rubric_id: str | None = rubric_snapshot.get("rubric_id")
    rubric: EvaluationRubric | None = None

    if rubric_id:
        rubric = await db.get(EvaluationRubric, rubric_id)

    if rubric is None:
        # Fall back to any published rubric (most recently created first)
        result = await db.execute(
            select(EvaluationRubric)
            .where(EvaluationRubric.rubric_status == RubricStatus.PUBLISHED)
            .order_by(EvaluationRubric.created_at.desc())
            .limit(1)
        )
        rubric = result.scalar_one_or_none()
        if rubric is not None:
            rubric_id = str(rubric.id)
            logger.info(
                "run_evaluation: no rubric in config_snapshot for attempt %s, "
                "using fallback rubric %s",
                attempt_id, rubric_id,
            )

    # Sanitize rubric dimensions before embedding in the prompt to prevent
    # LLM prompt injection from DB-stored data.
    raw_dims = rubric.dimensions if rubric else []
    sanitized_dims = _sanitize_rubric_dimensions(raw_dims if isinstance(raw_dims, list) else [])
    rubric_dimensions_text = json.dumps(sanitized_dims, indent=2)

    system_prompt = (
        "You are an expert technical interviewer evaluator. "
        "Evaluate the candidate's interview performance using the provided rubric. "
        "Use the tools to gather evidence from their responses, transcripts, and coding results. "
        "Be objective and evidence-based. For communication, use speech metrics from transcripts. "
        "Return a single JSON object matching the EvalAgentOutput schema after gathering sufficient evidence."
    )
    user_prompt = (
        f"Evaluate interview attempt {attempt_id}.\n\n"
        f"Rubric dimensions:\n{rubric_dimensions_text}\n\n"
        "Use get_responses, get_coding_results, and get_transcripts to gather evidence. "
        "Return JSON:\n"
        "{\n"
        '  "technical": [{"dimension_code": str, "score": float, "confidence": float, '
        '"rationale": str, "evidence_response_ids": [str]}],\n'
        '  "communication": [...],\n'
        '  "behavioural": [...],\n'
        '  "technical_insufficient": bool,\n'
        '  "communication_insufficient": bool,\n'
        '  "behavioural_insufficient": bool,\n'
        '  "overall_notes": str\n'
        "}"
    )

    template = await get_or_create_template(db, LLMOperationType.EVALUATION)
    llm_run = LLMRun(
        id=str(uuid.uuid4()),
        prompt_template_id=template.id,
        operation_type=LLMOperationType.EVALUATION,
        interview_attempt_id=attempt_id,
        agent_type="EvaluationAgent",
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
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    try:
        output: EvalAgentOutput = await runner.run(messages, EvalAgentOutput)
        llm_run.run_status = AsyncStatus.SUCCEEDED
    except LLMError as exc:
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_message = str(exc)
        await db.commit()
        logger.error("EvaluationAgent failed for attempt %s: %s", attempt_id, exc)
        return

    await db.flush()

    # Write EvaluationResult + EvaluationDimensionResult rows
    type_map: list[tuple[EvaluationType, list[DimensionScore], bool]] = [
        (EvaluationType.TECHNICAL, output.technical, output.technical_insufficient),
        (EvaluationType.COMMUNICATION, output.communication, output.communication_insufficient),
        (EvaluationType.BEHAVIOURAL, output.behavioural, output.behavioural_insufficient),
    ]

    for eval_type, dimensions, insufficient in type_map:
        if not dimensions and not insufficient:
            continue

        status = (
            EvaluationStatus.INSUFFICIENT_EVIDENCE if insufficient else EvaluationStatus.COMPLETED
        )
        total_score: float | None = None
        avg_confidence: float | None = None
        if dimensions and not insufficient:
            total_score = sum(d.score for d in dimensions) / len(dimensions)
            avg_confidence = sum(d.confidence for d in dimensions) / len(dimensions)

        eval_result = EvaluationResult(
            id=str(uuid.uuid4()),
            interview_attempt_id=attempt_id,
            evaluation_type=eval_type,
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

        for dim in dimensions:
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

    await db.commit()
    logger.info("EvaluationAgent completed for attempt %s", attempt_id)
