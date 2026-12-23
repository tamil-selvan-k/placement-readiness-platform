"""Post-interview agentic pipeline — 4-agent design (Phase A/B/C)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.models.report import InterviewReport

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def merge_report_payload(
    db: AsyncSession,
    attempt_id: str,
    key: str,
    value: dict[str, Any],
) -> None:
    """Atomically merge a single key into report_payload using PostgreSQL ``||``.

    This avoids the read-modify-write race that occurs when multiple Phase A
    agents run in parallel via ``asyncio.gather`` and each tries to overwrite
    the full JSONB column.
    """
    await db.execute(
        sa.update(InterviewReport)
        .where(InterviewReport.interview_attempt_id == attempt_id)
        .values(
            report_payload=sa.func.coalesce(
                InterviewReport.report_payload, sa.type_coerce({}, JSONB)
            ).op("||")(sa.type_coerce({key: value}, JSONB))
        )
    )
    await db.commit()
