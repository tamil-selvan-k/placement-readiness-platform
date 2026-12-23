"""Interview memory service: episodic Q&A and structured observation persistence.

All public functions are fail-open — exceptions are logged but never propagated
so that memory read/write failures never crash an in-progress interview.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Episodic memory (PostgreSQL — interview_episodic_memory table)
# ---------------------------------------------------------------------------


async def record_qa_pair(
    db: AsyncSession,
    attempt_id: str,
    question_text: str,
    response_text: str,
    section_code: str,
) -> None:
    """Append a Q&A pair to episodic memory after the candidate submits a response.

    Fail-open: any database error is logged and swallowed.
    """
    try:
        from sqlalchemy import func  # noqa: PLC0415

        from app.models.memory import InterviewEpisodicMemory  # noqa: PLC0415

        # Determine next sequence number

        seq_result = await db.execute(
            select(func.max(InterviewEpisodicMemory.sequence_number)).where(
                InterviewEpisodicMemory.interview_attempt_id == attempt_id
            )
        )
        max_seq: int = seq_result.scalar_one_or_none() or 0

        entry = InterviewEpisodicMemory(
            id=str(uuid.uuid4()),
            interview_attempt_id=attempt_id,
            sequence_number=max_seq + 1,
            section_code=section_code,
            question_text=question_text,
            response_text=response_text,
            key_claims=[],
            recorded_at=datetime.now(UTC),
        )
        db.add(entry)
        await db.flush()
    except Exception:  # noqa: BLE001
        logger.warning(
            "record_qa_pair failed for attempt_id=%s — episodic memory skipped.",
            attempt_id,
            exc_info=True,
        )


async def get_recent_qa_pairs(
    db: AsyncSession,
    attempt_id: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return the *limit* most recent Q&A pairs for context assembly.

    Returns an empty list on any error.
    """
    try:
        from app.models.memory import InterviewEpisodicMemory

        result = await db.execute(
            select(InterviewEpisodicMemory)
            .where(InterviewEpisodicMemory.interview_attempt_id == attempt_id)
            .order_by(InterviewEpisodicMemory.sequence_number.desc())
            .limit(limit)
        )
        rows = list(result.scalars().all())
        # Return in chronological order (oldest first)
        rows.reverse()
        return [
            {
                "sequence_number": r.sequence_number,
                "section_code": r.section_code,
                "question_text": r.question_text,
                "response_text": r.response_text,
                "key_claims": r.key_claims or [],
            }
            for r in rows
        ]
    except Exception:  # noqa: BLE001
        logger.warning(
            "get_recent_qa_pairs failed for attempt_id=%s — returning empty list.",
            attempt_id,
            exc_info=True,
        )
        return []


# ---------------------------------------------------------------------------
# Structured memory (PostgreSQL — interview_structured_memory table)
# ---------------------------------------------------------------------------


async def get_structured_memory(
    db: AsyncSession,
    attempt_id: str,
) -> dict[str, Any]:
    """Return the structured memory dict for *attempt_id*.

    Returns an empty dict on any error (fail-open).
    """
    try:
        from app.models.memory import InterviewStructuredMemory

        result = await db.execute(
            select(InterviewStructuredMemory).where(
                InterviewStructuredMemory.interview_attempt_id == attempt_id
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return {
                "covered_topics": [],
                "strengths": [],
                "weaknesses": [],
                "misconceptions": [],
                "unresolved_topics": [],
                "avoid_repeat": [],
            }
        return {
            "covered_topics": row.covered_topics or [],
            "strengths": row.strengths or [],
            "weaknesses": row.weaknesses or [],
            "misconceptions": row.misconceptions or [],
            "unresolved_topics": row.unresolved_topics or [],
            "avoid_repeat": row.avoid_repeat or [],
        }
    except Exception:  # noqa: BLE001
        logger.warning(
            "get_structured_memory failed for attempt_id=%s — returning empty dict.",
            attempt_id,
            exc_info=True,
        )
        return {}


async def update_structured_memory(
    db: AsyncSession,
    attempt_id: str,
    update: dict[str, Any],
) -> None:
    """Upsert structured memory for *attempt_id*.

    *update* may contain any subset of the tracked keys; only keys present are
    written.  New values are merged (append + deduplicate) with existing lists.

    Fail-open: any error is logged and swallowed.
    """
    if not update:
        return
    try:
        from app.models.memory import InterviewStructuredMemory

        result = await db.execute(
            select(InterviewStructuredMemory).where(
                InterviewStructuredMemory.interview_attempt_id == attempt_id
            )
        )
        row = result.scalar_one_or_none()

        if row is None:
            row = InterviewStructuredMemory(
                id=str(uuid.uuid4()),
                interview_attempt_id=attempt_id,
                covered_topics=[],
                strengths=[],
                weaknesses=[],
                misconceptions=[],
                unresolved_topics=[],
                avoid_repeat=[],
                updated_at=datetime.now(UTC),
            )
            db.add(row)

        def _merge(existing: list[Any], new_items: list[Any]) -> list[Any]:
            """Append *new_items* to *existing*, deduplicating by value."""
            combined = list(existing or [])
            seen = set(combined)
            for item in (new_items or []):
                if item not in seen:
                    combined.append(item)
                    seen.add(item)
            return combined

        # Map from update keys (from LLM response) to model attributes
        _key_map: dict[str, str] = {
            "new_covered_topics": "covered_topics",
            "strengths_observed": "strengths",
            "weaknesses_observed": "weaknesses",
            "misconceptions": "misconceptions",
            "unresolved_topics": "unresolved_topics",
            # Direct key names (also accepted)
            "covered_topics": "covered_topics",
            "strengths": "strengths",
            "weaknesses": "weaknesses",
            "avoid_repeat": "avoid_repeat",
        }

        mutated = False
        for update_key, attr_name in _key_map.items():
            if update_key in update:
                new_items = update[update_key]
                if isinstance(new_items, list) and new_items:
                    current = getattr(row, attr_name, []) or []
                    merged = _merge(current, new_items)
                    setattr(row, attr_name, merged)
                    mutated = True

        if mutated:
            row.updated_at = datetime.now(UTC)
            await db.flush()

    except Exception:  # noqa: BLE001
        logger.warning(
            "update_structured_memory failed for attempt_id=%s — skipping.",
            attempt_id,
            exc_info=True,
        )


# ---------------------------------------------------------------------------
# Context assembler
# ---------------------------------------------------------------------------


async def assemble_context(
    db: AsyncSession,
    attempt_id: str,
    current_question: str,
    current_response: str,
    *,
    job_role_name: str = "",
    job_role_description: str = "",
    resume_summary: str = "",
    rolling_summary: str = "",
    remaining_followups: int = 5,
) -> dict[str, Any]:
    """Build the full context dict passed to the follow-up LLM.

    Fetches recent Q&A pairs and covered-topics from the DB, merges with the
    caller-supplied immutable context, and returns a flat dict suitable for
    prompt template variable substitution.

    Fail-open: DB errors produce empty context fields.

    Returns:
        {
            "job_role_name": str,
            "job_role_description": str,
            "resume_summary": str,
            "rolling_summary": str,
            "current_question": str,
            "current_response": str,
            "recent_qa": str,           # formatted "Q: ...\\nA: ..." pairs
            "covered_topics": str,      # comma-separated
            "remaining_followups": int,
        }
    """
    # Fetch recent Q&A pairs
    recent_pairs = await get_recent_qa_pairs(db, attempt_id, limit=5)
    recent_qa_lines: list[str] = []
    for pair in recent_pairs:
        q_short = (pair.get("question_text") or "")[:300]
        a_short = (pair.get("response_text") or "")[:300]
        recent_qa_lines.append(f"Q: {q_short}\nA: {a_short}")
    recent_qa = "\n\n".join(recent_qa_lines) if recent_qa_lines else "(No prior Q&A)"

    # Fetch covered topics
    structured = await get_structured_memory(db, attempt_id)
    covered_list: list[str] = structured.get("covered_topics", [])
    covered_topics = ", ".join(covered_list) if covered_list else "(none yet)"

    return {
        "job_role_name": job_role_name,
        "job_role_description": job_role_description,
        "resume_summary": resume_summary,
        "rolling_summary": rolling_summary or "(no summary yet)",
        "current_question": current_question,
        "current_response": current_response,
        "recent_qa": recent_qa,
        "covered_topics": covered_topics,
        "remaining_followups": remaining_followups,
    }
