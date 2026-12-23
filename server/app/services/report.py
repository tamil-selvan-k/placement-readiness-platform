"""Phase 10 — ReportAgent: post-evaluation report and recommendation generation."""

import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.ai import LLMRun
from app.models.enums import (
    AsyncStatus,
    EvaluationType,
    LLMOperationType,
    RecommendationStatus,
    ReportSnapshotStatus,
    ReportStatus,
)
from app.models.evaluation import EvaluationDimensionResult, EvaluationResult
from app.models.interview import CandidateResponse, InterviewAttempt, InterviewQuestion
from app.models.recommendation import LearningResource, StudentRecommendation
from app.models.report import InterviewReport
from app.services.agent import AgentRunner, ToolDefinition
from app.services.llm import _PROVIDER_DEFAULTS, LLMError, create_llm_adapter
from app.services.prompts import get_or_create_template

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pydantic output schemas
# ---------------------------------------------------------------------------

class RecommendationItem(BaseModel):
    competency_name: str
    recommendation_text: str
    rationale: str
    priority: int = 3


class ReportAgentOutput(BaseModel):
    executive_summary: str
    strengths: list[str]
    areas_for_improvement: list[str]
    knowledge_gaps: list[str]
    recommendations: list[RecommendationItem] = []
    speech_feedback_summary: str = ""


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _make_tools(db: AsyncSession, attempt_id: str) -> list[ToolDefinition]:

    async def get_evaluation_summary() -> dict[str, Any]:
        q = select(EvaluationResult).where(
            EvaluationResult.interview_attempt_id == attempt_id
        )
        eval_results = (await db.execute(q)).scalars().all()
        summary: dict[str, Any] = {}
        for er in eval_results:
            dim_q = select(EvaluationDimensionResult).where(
                EvaluationDimensionResult.evaluation_result_id == er.id
            )
            dims = (await db.execute(dim_q)).scalars().all()
            summary[str(er.evaluation_type)] = {
                "overall_score": float(er.score) if er.score is not None else None,
                "status": str(er.evaluation_status),
                "dimensions": [
                    {
                        "code": d.dimension_code_snapshot,
                        "score": float(d.score) if d.score is not None else None,
                        "confidence": float(d.confidence) if d.confidence is not None else None,
                        "rationale": d.rationale,
                    }
                    for d in dims
                ],
            }
        return summary

    async def search_learning_resources(
        skill_gaps: list[str], limit: int = 5
    ) -> list[dict[str, Any]]:
        limit = min(max(1, int(limit)), 20)
        q = select(LearningResource).where(LearningResource.is_active.is_(True))
        if skill_gaps:
            # Filter to resources whose title or description mentions at least one skill gap.
            # Cap at 10 gaps to keep the OR clause bounded.
            # Escape SQL LIKE wildcards in LLM-generated strings to avoid unintended
            # pattern expansion (e.g. "50% faster" matching everything).
            def _escape(s: str) -> str:
                return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

            gap_filters = [
                or_(
                    LearningResource.title.ilike(f"%{_escape(gap)}%"),
                    LearningResource.description.ilike(f"%{_escape(gap)}%"),
                )
                for gap in skill_gaps[:10]
            ]
            q = q.where(or_(*gap_filters))
        q = q.limit(limit)
        resources = (await db.execute(q)).scalars().all()
        return [
            {
                "id": str(r.id),
                "title": r.title,
                "resource_type": str(r.resource_type),
                "url": r.resource_url,
                "description": r.description or "",
                "difficulty": str(r.difficulty_level) if r.difficulty_level else None,
                "estimated_minutes": r.estimated_minutes,
            }
            for r in resources
        ]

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
            }
            for iq, resp in rows
        ]

    return [
        ToolDefinition(
            name="get_evaluation_summary",
            description="Get the full evaluation scores and dimension breakdown for this interview.",
            parameters_schema={"type": "object", "properties": {}},
            fn=get_evaluation_summary,
        ),
        ToolDefinition(
            name="get_responses",
            description=(
                "Fetch candidate Q&A pairs for this interview. "
                "Use this when evaluation scores are empty to build report from raw responses."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "section_type": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                        "description": "Optional section filter (omit or null for all sections)",
                    },
                },
            },
            fn=get_responses,
        ),
        ToolDefinition(
            name="search_learning_resources",
            description="Search for relevant learning resources given skill gaps.",
            parameters_schema={
                "type": "object",
                "properties": {
                    "skill_gaps": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of skill or competency names to find resources for",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max resources to return (default 5)",
                    },
                },
                "required": ["skill_gaps"],
            },
            fn=search_learning_resources,
        ),
    ]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def generate_report(db: AsyncSession, attempt_id: str) -> None:
    """Delegate to synthesis step + roadmap/feedback agent (backward-compat wrapper).

    The 4-agent pipeline replaces the single ReportAgent.  This function
    preserves the original signature so existing callers (tests, scripts) work
    unchanged.  The ``db`` session parameter is accepted but unused — each
    agent opens its own session.
    """
    from app.services.agents.roadmap_feedback import run_roadmap_feedback  # noqa: PLC0415
    from app.services.agents.synthesis import run_synthesis_step  # noqa: PLC0415

    await run_synthesis_step(attempt_id)
    await run_roadmap_feedback(attempt_id)


async def _generate_report_legacy(db: AsyncSession, attempt_id: str) -> None:
    """Original single-agent report generation (retained for reference only — not called)."""
    settings = get_settings()
    adapter = create_llm_adapter(settings)

    attempt = await db.get(InterviewAttempt, attempt_id)
    if attempt is None:
        logger.error("generate_report: attempt %s not found", attempt_id)
        return

    # Upsert: use existing stub if already created by the pipeline launcher
    existing_result = await db.execute(
        select(InterviewReport).where(InterviewReport.interview_attempt_id == attempt_id)
    )
    report = existing_result.scalar_one_or_none()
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
        "You are a senior engineer who just finished interviewing this candidate. "
        "You are writing feedback as if you are speaking directly to them — honest, specific, "
        "and genuinely helpful. "
        "CRITICAL RULES you must follow without exception:\n"
        "1. Never write generic advice. Every sentence about a weakness must reference a "
        "   SPECIFIC moment from this interview — quote the candidate's exact words where possible.\n"
        "2. Use this structure for each gap: 'When you answered [question topic], you said "
        "   \"[their exact words]\". This revealed [specific gap]. Here is how to think about "
        "   it differently: [correct mental model].'\n"
        "3. Strengths must also be specific: name the question and what the candidate said that "
        "   impressed you.\n"
        "4. The executive_summary must read like you are telling a friend what happened in this "
        "   interview — not a formal document.\n"
        "5. If evaluation scores are unavailable, use get_responses to read their answers "
        "   directly and derive your feedback from what they actually said.\n"
        "6. Never return empty arrays. If you have no data, say so explicitly in the field.\n"
        "7. Recommendations must name a specific skill gap from THIS interview and link it to "
        "   a concrete next step (a topic to study, a project to build, a concept to revisit)."
    )
    user_prompt = (
        f"Generate a comprehensive feedback report for interview attempt {attempt_id}.\n\n"
        "Steps:\n"
        "1. Call get_evaluation_summary to get scores (may be empty — that is OK).\n"
        "2. Always call get_responses to read the candidate's exact answers — these are the "
        "   raw material for specific, non-generic feedback.\n"
        "3. For each knowledge gap or weakness, find the exact response that revealed it and "
        "   quote it in your feedback.\n"
        "4. Write the report as if speaking directly to the candidate.\n\n"
        "Return JSON:\n"
        "{\n"
        '  "executive_summary": str,\n'
        '  "strengths": [str],\n'
        '  "areas_for_improvement": [str],\n'
        '  "knowledge_gaps": [str],\n'
        '  "recommendations": [{"competency_name": str, "recommendation_text": str, '
        '"rationale": str, "priority": int}],\n'
        '  "speech_feedback_summary": str\n'
        "}"
    )

    template = await get_or_create_template(db, LLMOperationType.REPORT_GENERATION)
    llm_run = LLMRun(
        id=str(uuid.uuid4()),
        prompt_template_id=template.id,
        operation_type=LLMOperationType.REPORT_GENERATION,
        interview_attempt_id=attempt_id,
        agent_type="ReportAgent",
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
        output: ReportAgentOutput = await runner.run(messages, ReportAgentOutput)
        llm_run.run_status = AsyncStatus.SUCCEEDED
    except LLMError as exc:
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_message = str(exc)
        report.report_status = ReportStatus.FAILED
        await db.commit()
        logger.error("ReportAgent failed for attempt %s: %s", attempt_id, exc)
        return

    # Compute the mandatory weighted overall score — never delegated to the LLM.
    # Formula: Overall = (Technical × 0.98) + (Communication × 0.02)
    tech_eval = (
        await db.execute(
            select(EvaluationResult)
            .where(
                EvaluationResult.interview_attempt_id == attempt_id,
                EvaluationResult.evaluation_type == EvaluationType.TECHNICAL,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    comm_eval = (
        await db.execute(
            select(EvaluationResult)
            .where(
                EvaluationResult.interview_attempt_id == attempt_id,
                EvaluationResult.evaluation_type == EvaluationType.COMMUNICATION,
            )
            .limit(1)
        )
    ).scalar_one_or_none()

    overall_weighted_score: float | None = None
    if (
        tech_eval is not None
        and tech_eval.score is not None
        and comm_eval is not None
        and comm_eval.score is not None
    ):
        overall_weighted_score = float(tech_eval.score) * 0.98 + float(comm_eval.score) * 0.02

    payload: dict[str, Any] = {
        "executive_summary": output.executive_summary,
        "strengths": output.strengths,
        "areas_for_improvement": output.areas_for_improvement,
        "knowledge_gaps": output.knowledge_gaps,
        "speech_feedback_summary": output.speech_feedback_summary,
        "overall_weighted_score": overall_weighted_score,
    }
    content_sha256 = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()
    ).hexdigest()

    report.report_payload = payload
    report.report_status = ReportStatus.READY
    report.snapshot_status = ReportSnapshotStatus.FINAL
    report.generated_by_llm_run_id = llm_run.id
    report.content_sha256 = content_sha256
    report.generated_at = datetime.now(UTC)
    report.finalized_at = datetime.now(UTC)

    # Link recommendations to the TECHNICAL EvaluationResult so they can be
    # scoped to this specific attempt when queried via the reports endpoint.
    source_eval_id: str | None = str(tech_eval.id) if tech_eval is not None else None

    sp_id = attempt.student_profile_id
    for rec_item in output.recommendations:
        rec = StudentRecommendation(
            id=str(uuid.uuid4()),
            student_profile_id=sp_id,
            source_evaluation_result_id=source_eval_id,
            recommendation_text=rec_item.recommendation_text,
            rationale=rec_item.rationale,
            priority=rec_item.priority,
            recommendation_status=RecommendationStatus.ACTIVE,
        )
        db.add(rec)

    await db.commit()
    logger.info("ReportAgent completed for attempt %s, report %s", attempt_id, report.id)
