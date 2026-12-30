"""ARQ worker — 4-agent post-interview report pipeline.

Start the worker process:
    arq app.workers.arq_worker.WorkerSettings

The job function run_post_interview_pipeline is enqueued by ws.py when an
interview completes, and by report_pipeline_worker.py for orphan recovery.

ARQ handles retries (max_tries=3), job deduplication via job_id, timeout
enforcement, and result persistence for debugging.

Pipeline phases
---------------
Phase A — parallel (asyncio.gather, return_exceptions=True):
  TechnicalAnalysisAgent   — scores technical Q&A, coding, system design
  ExperienceAnalysisAgent  — scores behavioural competencies
  CommunicationAnalysisAgent — scores speech quality

Phase B — sequential:
  SynthesisStep            — single LLM call, unifies Phase A outputs;
                             scoring formula hardcoded in Python:
                             Overall = Technical×0.98 + Communication×0.02

Phase C — sequential:
  RoadmapAndFeedbackAgent  — mentor-feel feedback + learning roadmap

Idempotency: each agent checks its output key in report_payload before running.
Each agent opens its own DB session — never shared across asyncio.gather.
"""

from __future__ import annotations

import asyncio
import logging
import uuid as _uuid
from typing import Any

import arq

logger = logging.getLogger(__name__)


def _raise_for_phase_a_failures(results: list[Any], attempt_id: str) -> None:
    """Prevent a partial Phase A result from being finalized as a successful report."""
    failures = [
        f"task {index}: {result}"
        for index, result in enumerate(results)
        if isinstance(result, BaseException)
    ]
    if failures:
        raise RuntimeError(
            f"Phase A analysis incomplete for attempt {attempt_id}: " + "; ".join(failures)
        )


async def run_post_interview_pipeline(ctx: dict[str, Any], attempt_id: str) -> str:
    """Execute the 4-agent pipeline for a completed interview attempt.

    ARQ retries this up to max_tries times on unhandled exceptions.  Explicit
    FAILED status writes are done inside the function so the client stops
    polling even if retries are exhausted.
    """
    from sqlalchemy import select as _select
    from sqlalchemy.exc import IntegrityError

    from app.database import async_session_factory
    from app.models.enums import ReportSnapshotStatus, ReportStatus
    from app.models.report import InterviewReport
    from app.services.agents.communication_analysis import run_communication_analysis
    from app.services.agents.experience_analysis import run_experience_analysis
    from app.services.agents.roadmap_feedback import run_roadmap_feedback
    from app.services.agents.synthesis import run_synthesis_step
    from app.services.agents.technical_analysis import run_technical_analysis

    try:
        # Duplicate guard: use SELECT FOR UPDATE so two concurrent workers
        # racing on the same attempt each see the latest status.
        async with async_session_factory() as db:
            report = (
                await db.execute(
                    _select(InterviewReport)
                    .where(InterviewReport.interview_attempt_id == attempt_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()

            if report is None:
                # Stub not created yet (crash between transition and stub write).
                # Create it now so we can proceed.
                report = InterviewReport(
                    id=str(_uuid.uuid4()),
                    interview_attempt_id=attempt_id,
                    report_status=ReportStatus.GENERATING,
                    snapshot_status=ReportSnapshotStatus.DRAFT,
                    version_number=1,
                )
                db.add(report)
                try:
                    await db.commit()
                except IntegrityError:
                    # attempt_id not found in interview_attempt (stale job) — skip
                    logger.warning(
                        "arq_worker: attempt %s not found in DB — skipping stale job",
                        attempt_id,
                    )
                    return "skipped:stale"
            elif report.report_status in (
                ReportStatus.GENERATING,
                ReportStatus.READY,
                ReportStatus.FAILED,
                ReportStatus.ARCHIVED,
            ):
                # GENERATING: a concurrent worker is already running this pipeline.
                # Skip rather than race — StudentRecommendation has no uniqueness
                # constraint, so two workers in Phase C would create duplicate rows.
                # On legitimate retry, the except block resets status → PENDING first,
                # so the next try always arrives here with PENDING.
                logger.info(
                    "arq_worker: pipeline skipped for attempt %s — report already %s",
                    attempt_id,
                    report.report_status,
                )
                return f"skipped:{report.report_status}"
            else:
                # PENDING → GENERATING
                report.report_status = ReportStatus.GENERATING
                await db.commit()

        # ------------------------------------------------------------------ #
        # Phase A — run three analysis agents in parallel                      #
        # Each agent opens its OWN session — never share sessions across gather #
        # ------------------------------------------------------------------ #
        tasks = []
        async with async_session_factory() as db:
            current_report = (
                await db.execute(
                    _select(InterviewReport).where(
                        InterviewReport.interview_attempt_id == attempt_id
                    )
                )
            ).scalar_one_or_none()
            current_payload = (current_report.report_payload or {}) if current_report else {}

        if "technical_analysis" not in current_payload:
            tasks.append(run_technical_analysis(attempt_id))
        if "experience_analysis" not in current_payload:
            tasks.append(run_experience_analysis(attempt_id))
        if "communication_analysis" not in current_payload:
            tasks.append(run_communication_analysis(attempt_id))

        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            _raise_for_phase_a_failures(results, attempt_id)


        # ------------------------------------------------------------------ #
        # Phase B — synthesis (sequential, idempotent)                         #
        # ------------------------------------------------------------------ #
        async with async_session_factory() as db:
            updated_report = (
                await db.execute(
                    _select(InterviewReport).where(
                        InterviewReport.interview_attempt_id == attempt_id
                    )
                )
            ).scalar_one_or_none()
            updated_payload = (updated_report.report_payload or {}) if updated_report else {}

        if "candidate_profile" not in updated_payload:
            await run_synthesis_step(attempt_id)

        # ------------------------------------------------------------------ #
        # Phase C — roadmap + feedback (sequential, idempotent)                #
        # ------------------------------------------------------------------ #
        async with async_session_factory() as db:
            final_report = (
                await db.execute(
                    _select(InterviewReport).where(
                        InterviewReport.interview_attempt_id == attempt_id
                    )
                )
            ).scalar_one_or_none()
            final_payload = (final_report.report_payload or {}) if final_report else {}

        if "mentor_feedback" not in final_payload:
            await run_roadmap_feedback(attempt_id)

        logger.info("arq_worker: pipeline complete for attempt %s", attempt_id)
        return "ok"

    except Exception as exc:
        logger.error(
            "arq_worker: pipeline failed for attempt %s: %s",
            attempt_id, exc, exc_info=True,
        )
        job_try: int = ctx.get("job_try", 1)
        if job_try >= WorkerSettings.max_tries:
            # Last retry: mark FAILED so the client stops polling, then re-raise
            # so ARQ stores the exception as the job result for debugging.
            try:
                async with async_session_factory() as db:
                    failed_report = (
                        await db.execute(
                            _select(InterviewReport).where(
                                InterviewReport.interview_attempt_id == attempt_id
                            )
                        )
                    ).scalar_one_or_none()
                    if failed_report is not None and failed_report.report_status not in (
                        ReportStatus.READY,
                        ReportStatus.FAILED,
                    ):
                        failed_report.report_status = ReportStatus.FAILED
                        await db.commit()
                        logger.info(
                            "arq_worker: marked report FAILED for attempt %s after %d tries",
                            attempt_id, job_try,
                        )
            except Exception as inner_exc:
                logger.error(
                    "arq_worker: could not mark report FAILED for attempt %s: %s",
                    attempt_id, inner_exc,
                )
            raise  # store the original exception as the ARQ job result
        else:
            # Non-final retry: reset to PENDING so the duplicate guard lets the
            # next try through.  Without this, the guard would see GENERATING and
            # return early, silently skipping all future retries.
            try:
                async with async_session_factory() as db:
                    retry_report = (
                        await db.execute(
                            _select(InterviewReport).where(
                                InterviewReport.interview_attempt_id == attempt_id
                            )
                        )
                    ).scalar_one_or_none()
                    if retry_report is not None and retry_report.report_status == ReportStatus.GENERATING:
                        retry_report.report_status = ReportStatus.PENDING
                        await db.commit()
            except Exception as inner_exc:
                logger.error(
                    "arq_worker: could not reset report to PENDING for attempt %s: %s",
                    attempt_id, inner_exc,
                )
            # ARQ only schedules a retry for arq.Retry — a bare `raise` of any
            # other exception type is treated as a permanent failure regardless of
            # max_tries/retry_jobs settings.  Use exponential backoff: 30s, 60s.
            defer = 30 * (2 ** (job_try - 1))
            raise arq.Retry(defer=defer) from None


def _get_redis_settings():  # type: ignore[no-untyped-def]
    from arq.connections import RedisSettings  # noqa: PLC0415

    from app.config import get_settings  # noqa: PLC0415
    return RedisSettings.from_dsn(get_settings().REDIS_URL)


class WorkerSettings:
    """ARQ WorkerSettings — start with: arq app.workers.arq_worker.WorkerSettings"""

    functions = [run_post_interview_pipeline]
    redis_settings = _get_redis_settings()  # type: ignore[no-untyped-call]
    max_jobs = 10
    job_timeout = 600        # 10 min max per pipeline run
    keep_result = 3600       # keep job result 1 hour for debugging
    retry_jobs = True
    max_tries = 3
