"""Report pipeline recovery worker — ARQ safety net.

Normal flow: ws.py enqueues 'run_post_interview_pipeline' via ARQ on interview
completion.  This worker is a DB-poll safety net that fires when ARQ drops a
job (Redis restart, network blip, server crash before enqueue completed).

Runs at startup then every 15 minutes.  Finds COMPLETED attempts whose report
is missing or stuck PENDING/GENERATING and re-enqueues them via ARQ.

ARQ deduplicates via job_id so re-enqueuing an already-queued attempt is a
no-op.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import select, text

from app.database import async_session_factory
from app.models.enums import ReportSnapshotStatus, ReportStatus
from app.models.report import InterviewReport

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)

_RECOVERY_INTERVAL_SECONDS: int = 900  # 15 minutes
_STUCK_THRESHOLD_MINUTES: int = 10
_BATCH_SIZE: int = 20


async def _find_orphaned_attempt_ids(db: AsyncSession) -> list[str]:
    """Return attempt IDs that are COMPLETED but have no READY report yet."""
    result = await db.execute(
        text(
            """
            SELECT ia.id::text
            FROM interview_attempt ia
            LEFT JOIN interview_report ir
                   ON ir.interview_attempt_id = ia.id
            WHERE ia.attempt_status = 'COMPLETED'
              AND (
                    -- No stub at all
                    ir.id IS NULL
                    -- Stuck PENDING/GENERATING for more than the threshold
                    OR (
                        ir.report_status IN ('PENDING', 'GENERATING')
                        AND ir.created_at < NOW() - (:stuck_minutes * INTERVAL '1 minute')
                    )
                    -- FAILED within the last 24 hours — eligible for one more attempt
                    OR (
                        ir.report_status = 'FAILED'
                        AND ir.created_at > NOW() - INTERVAL '24 hours'
                    )
              )
            LIMIT :limit
            """
        ),
        {"stuck_minutes": _STUCK_THRESHOLD_MINUTES, "limit": _BATCH_SIZE},
    )
    return [row[0] for row in result.fetchall()]


async def _ensure_stub_and_enqueue(attempt_id: str) -> None:
    """Create a PENDING stub if none exists, reset stuck GENERATING → PENDING, then enqueue."""
    from app.workers.arq_pool import get_arq_pool

    async with async_session_factory() as db:
        existing = (
            await db.execute(
                select(InterviewReport)
                .where(InterviewReport.interview_attempt_id == attempt_id)
                .with_for_update(skip_locked=True)
            )
        ).scalar_one_or_none()

        if existing is None:
            db.add(
                InterviewReport(
                    id=str(uuid.uuid4()),
                    interview_attempt_id=attempt_id,
                    report_status=ReportStatus.PENDING,
                    snapshot_status=ReportSnapshotStatus.DRAFT,
                    version_number=1,
                )
            )
            await db.commit()
            log.info("report_pipeline_worker: created stub for orphaned attempt %s", attempt_id)
        elif existing.report_status in (ReportStatus.GENERATING, ReportStatus.FAILED):
            # Stuck GENERATING or recoverable FAILED — the ARQ worker skip guard
            # would see these statuses and do nothing.  Reset to PENDING so the
            # re-enqueued job can proceed.
            existing.report_status = ReportStatus.PENDING
            await db.commit()
            log.info(
                "report_pipeline_worker: reset %s → PENDING for attempt %s",
                existing.report_status, attempt_id,
            )

    pool = await get_arq_pool()
    # ARQ treats any existing result key as "job already done" and silently
    # drops enqueue calls for the same job_id — even failure results.
    # Delete the stale result so the recovery re-enqueue actually lands.
    await pool.delete(f"arq:result:pipeline:{attempt_id}")
    await pool.enqueue_job(
        "run_post_interview_pipeline",
        attempt_id,
        _job_id=f"pipeline:{attempt_id}",
    )
    log.info("report_pipeline_worker: re-enqueued pipeline for attempt %s", attempt_id)


async def _run_recovery() -> None:
    """Find orphaned attempts and re-enqueue their pipelines."""
    try:
        async with async_session_factory() as db:
            attempt_ids = await _find_orphaned_attempt_ids(db)

        if not attempt_ids:
            return

        log.info(
            "report_pipeline_worker: found %d orphaned attempt(s) — recovering",
            len(attempt_ids),
        )
        for attempt_id in attempt_ids:
            try:
                await _ensure_stub_and_enqueue(attempt_id)
            except Exception as exc:  # noqa: BLE001
                log.error(
                    "report_pipeline_worker: recovery failed for attempt %s: %s",
                    attempt_id, exc,
                )

    except Exception as exc:  # noqa: BLE001
        log.exception("report_pipeline_worker: recovery scan error: %s", exc)


async def run_report_pipeline_worker() -> None:
    """Recovery worker: run at startup then every 15 minutes until cancelled."""
    log.info(
        "Report pipeline recovery worker starting (interval=%ds)", _RECOVERY_INTERVAL_SECONDS
    )

    while True:
        try:
            await _run_recovery()
        except asyncio.CancelledError:
            log.info("Report pipeline recovery worker stopping")
            break
        except Exception as exc:  # noqa: BLE001
            log.exception("report_pipeline_worker: unexpected error: %s", exc)

        try:
            await asyncio.sleep(_RECOVERY_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            log.info("Report pipeline recovery worker stopping")
            break
