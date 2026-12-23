"""RoadmapAndFeedbackAgent — Phase C: mentor-feel feedback + learning roadmap.

Writes to:
  - report_payload["mentor_feedback"], ["roadmap"], ["strengths"],
    ["areas_for_improvement"], ["executive_summary"]
  - StudentRecommendation rows

Mentor feedback contract (enforced via system prompt):
  Every mentor_feedback entry MUST follow:
  "When you answered [question], you said '[exact quote]' — this revealed [gap].
   Here is how to think about it differently: [correction]."
  Generic observations not tied to a specific interview moment are forbidden.
"""

import logging
import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import async_session_factory
from app.models.ai import LLMRun
from app.models.enums import (
    AsyncStatus,
    LLMOperationType,
    RecommendationStatus,
    ReportSnapshotStatus,
    ReportStatus,
    ResourceType,
)
from app.models.evaluation import EvaluationResult
from app.models.interview import CandidateResponse, InterviewAttempt, InterviewQuestion
from app.models.recommendation import LearningResource, StudentRecommendation
from app.models.report import InterviewReport
from app.services.agent import AgentRunner, ToolDefinition
from app.services.llm import _PROVIDER_DEFAULTS, LLMError, create_llm_adapter
from app.services.prompts import get_or_create_template

logger = logging.getLogger(__name__)

_MAX_TURNS = 12


# ---------------------------------------------------------------------------
# Output schemas
# ---------------------------------------------------------------------------

class MentorFeedbackItem(BaseModel):
    gap_title: str
    moment: str  # "When you answered X you said Y"
    why_wrong: str
    correct_mental_model: str
    how_to_fix: str
    resources: list[dict[str, Any]] = []


class RoadmapItem(BaseModel):
    week: int
    focus: str
    actions: list[str] = []
    resources: list[dict[str, Any]] = []


class RoadmapFeedbackOutput(BaseModel):
    executive_summary: str = ""
    strengths: list[str] = []
    areas_for_improvement: list[str] = []
    mentor_feedback: list[MentorFeedbackItem] = []
    roadmap: list[RoadmapItem] = []


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _make_tools(db: AsyncSession, attempt_id: str) -> list[ToolDefinition]:

    async def search_learning_resources(
        skill_gaps: list[str], limit: int = 5
    ) -> list[dict[str, Any]]:
        limit = min(max(1, int(limit)), 20)
        q = select(LearningResource).where(LearningResource.is_active.is_(True))
        if skill_gaps:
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

    async def fetch_web_resources(query: str, skill_gap: str) -> list[dict[str, Any]]:
        """Stub — web fetch not yet implemented. Called only if DB returns < 2 results."""
        logger.info(
            "fetch_web_resources stub called for skill_gap=%r query=%r (attempt %s)",
            skill_gap, query, attempt_id,
        )
        return [
            {
                "title": f"Search: {query}",
                "url": "",
                "description": "Web fetch not yet implemented",
            }
        ]

    async def store_fetched_resource(
        title: str,
        url: str,
        description: str,
        skill_gap: str,
    ) -> dict[str, Any]:
        """Save a web-fetched resource to the learning_resource table.

        Note: source/institution_id/fetched_at columns are pending migration.
        Currently saves the resource with available fields only.
        """
        resource = LearningResource(
            id=str(uuid.uuid4()),
            title=title[:240],
            description=description or None,
            resource_type=ResourceType.OTHER,
            resource_url=url or f"https://example.com/search?q={skill_gap}",
            is_active=True,
        )
        db.add(resource)
        await db.flush()
        logger.info(
            "store_fetched_resource: saved resource %r for gap=%r (attempt %s)",
            title, skill_gap, attempt_id,
        )
        return {"resource_id": str(resource.id), "title": title}

    async def get_candidate_responses() -> list[dict[str, Any]]:
        """Fetch all Q&A pairs for the attempt (needed to quote exact words)."""
        q = (
            select(InterviewQuestion, CandidateResponse)
            .join(
                CandidateResponse,
                CandidateResponse.interview_question_id == InterviewQuestion.id,
                isouter=True,
            )
            .where(InterviewQuestion.interview_attempt_id == attempt_id)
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

    return [
        ToolDefinition(
            name="search_learning_resources",
            description=(
                "Search the DB for learning resources matching skill gaps. "
                "Returns up to `limit` resources. If fewer than 2 results are found "
                "for a gap, call fetch_web_resources as a fallback."
            ),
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
                        "description": "Max resources to return (default 5, max 20)",
                    },
                },
                "required": ["skill_gaps"],
            },
            fn=search_learning_resources,
        ),
        ToolDefinition(
            name="fetch_web_resources",
            description=(
                "Fallback web search for resources when search_learning_resources "
                "returns < 2 results for a gap. STUB — not yet implemented."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query string",
                    },
                    "skill_gap": {
                        "type": "string",
                        "description": "The skill gap being addressed",
                    },
                },
                "required": ["query", "skill_gap"],
            },
            fn=fetch_web_resources,
        ),
        ToolDefinition(
            name="store_fetched_resource",
            description=(
                "Save a web-fetched resource to the learning_resource table "
                "so future runs can find it via search_learning_resources."
            ),
            parameters_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Resource title"},
                    "url": {"type": "string", "description": "Resource URL"},
                    "description": {"type": "string", "description": "Resource description"},
                    "skill_gap": {
                        "type": "string",
                        "description": "The skill gap this resource addresses",
                    },
                },
                "required": ["title", "url", "description", "skill_gap"],
            },
            fn=store_fetched_resource,
        ),
        ToolDefinition(
            name="get_candidate_responses",
            description=(
                "Fetch all Q&A pairs for this interview. Required to quote the "
                "candidate's exact words in mentor_feedback entries."
            ),
            parameters_schema={"type": "object", "properties": {}},
            fn=get_candidate_responses,
        ),
    ]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_roadmap_feedback(attempt_id: str) -> None:
    """Run RoadmapAndFeedbackAgent with its own DB session. Idempotent."""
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
            and "mentor_feedback" in report.report_payload
        ):
            logger.info(
                "RoadmapAndFeedbackAgent: already complete for attempt %s, skipping",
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
        logger.error("RoadmapAndFeedbackAgent: attempt %s not found", attempt_id)
        return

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

    payload = report.report_payload or {}
    candidate_profile = payload.get("candidate_profile", {})

    system_prompt = (
        "You are a senior engineer who just finished interviewing this candidate. "
        "You are writing feedback as if you are speaking directly to them — honest, specific, "
        "and genuinely helpful. "
        "\n\n"
        "CRITICAL RULES you must follow without exception:\n"
        "1. ALWAYS call get_candidate_responses FIRST to get the candidate's exact words.\n"
        "2. Every mentor_feedback entry MUST use this structure:\n"
        '   moment: "When you answered [question], you said \'[exact quote]\'".\n'
        "   why_wrong: explain what the answer revealed.\n"
        "   correct_mental_model: the right way to think about it.\n"
        "   how_to_fix: concrete study/practice step.\n"
        "3. NEVER write generic advice. Every weakness must reference a SPECIFIC moment from "
        "   this interview with the candidate's exact words quoted.\n"
        "4. For each gap, search for resources with search_learning_resources. "
        "   If fewer than 2 results are found, call fetch_web_resources and then "
        "   store_fetched_resource to cache it.\n"
        "5. The roadmap must be a realistic week-by-week plan (3-6 weeks).\n"
        "6. Never return empty arrays. If you have no data, say so explicitly.\n"
        "7. Strengths must name the specific question and what the candidate said well.\n"
    )
    user_prompt = (
        f"Generate mentor feedback and roadmap for interview attempt {attempt_id}.\n\n"
        f"Candidate profile summary: {candidate_profile}\n\n"
        "Steps:\n"
        "1. Call get_candidate_responses to read the full interview transcript.\n"
        "2. For each significant gap in the candidate profile, identify the exact "
        "   interview moment that revealed it.\n"
        "3. Search for learning resources for each gap.\n"
        "4. Write mentor_feedback entries anchored to specific moments.\n"
        "5. Write a 3-6 week roadmap.\n\n"
        "Return JSON:\n"
        "{\n"
        '  "executive_summary": str,\n'
        '  "strengths": [str],\n'
        '  "areas_for_improvement": [str],\n'
        '  "mentor_feedback": [{"gap_title": str, "moment": str, "why_wrong": str, '
        '"correct_mental_model": str, "how_to_fix": str, '
        '"resources": [{"title": str, "url": str}]}],\n'
        '  "roadmap": [{"week": int, "focus": str, "actions": [str], '
        '"resources": [{"title": str, "url": str}]}]\n'
        "}"
    )

    template = await get_or_create_template(db, LLMOperationType.REPORT_GENERATION)
    llm_run = LLMRun(
        id=str(uuid.uuid4()),
        prompt_template_id=template.id,
        operation_type=LLMOperationType.REPORT_GENERATION,
        interview_attempt_id=attempt_id,
        agent_type="RoadmapAndFeedbackAgent",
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
        output: RoadmapFeedbackOutput = await runner.run(messages, RoadmapFeedbackOutput)
        llm_run.run_status = AsyncStatus.SUCCEEDED
    except LLMError as exc:
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_message = str(exc)
        await db.commit()
        logger.error("RoadmapAndFeedbackAgent failed for attempt %s: %s", attempt_id, exc)
        raise

    # Write to report_payload
    new_payload = dict(payload)
    new_payload["executive_summary"] = output.executive_summary
    new_payload["strengths"] = output.strengths
    new_payload["areas_for_improvement"] = output.areas_for_improvement
    new_payload["mentor_feedback"] = [item.model_dump() for item in output.mentor_feedback]
    new_payload["roadmap"] = [item.model_dump() for item in output.roadmap]
    report.report_payload = new_payload

    # Find technical EvaluationResult for linking recommendations
    tech_eval = (
        await db.execute(
            select(EvaluationResult).where(
                EvaluationResult.interview_attempt_id == attempt_id,
            ).limit(1)
        )
    ).scalar_one_or_none()
    source_eval_id: str | None = str(tech_eval.id) if tech_eval is not None else None
    sp_id = str(attempt.student_profile_id)

    # Write StudentRecommendation rows from mentor_feedback gaps
    for item in output.mentor_feedback:
        rec = StudentRecommendation(
            id=str(uuid.uuid4()),
            student_profile_id=sp_id,
            source_evaluation_result_id=source_eval_id,
            recommendation_text=item.how_to_fix,
            rationale=f"{item.moment} — {item.why_wrong}",
            priority=3,
            recommendation_status=RecommendationStatus.ACTIVE,
        )
        db.add(rec)

    # Finalize report status
    report.report_status = ReportStatus.READY
    report.snapshot_status = ReportSnapshotStatus.FINAL
    report.generated_by_llm_run_id = llm_run.id

    import hashlib
    import json
    from datetime import UTC, datetime
    content_sha256 = hashlib.sha256(
        json.dumps(new_payload, sort_keys=True, default=str).encode()
    ).hexdigest()
    report.content_sha256 = content_sha256
    report.generated_at = datetime.now(UTC)
    report.finalized_at = datetime.now(UTC)

    await db.commit()
    logger.info("RoadmapAndFeedbackAgent completed for attempt %s", attempt_id)
