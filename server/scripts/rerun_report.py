"""Re-run the post-interview pipeline for a specific attempt."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uuid

from sqlalchemy import select

from app.database import async_session_factory
from app.models.enums import ReportSnapshotStatus, ReportStatus
from app.models.report import InterviewReport
from app.services.evaluation import run_evaluation
from app.services.report import generate_report


async def main(attempt_id: str) -> None:
    print(f"Re-running pipeline for attempt {attempt_id}")

    # Ensure stub report exists
    async with async_session_factory() as db:
        existing = (await db.execute(
            select(InterviewReport).where(InterviewReport.interview_attempt_id == attempt_id)
        )).scalar_one_or_none()
        if existing is None:
            db.add(InterviewReport(
                id=str(uuid.uuid4()),
                interview_attempt_id=attempt_id,
                report_status=ReportStatus.GENERATING,
                snapshot_status=ReportSnapshotStatus.DRAFT,
                version_number=1,
            ))
            await db.commit()
            print("Created stub report with GENERATING status")
        else:
            print(f"Existing report found: status={existing.report_status}")
            existing.report_status = ReportStatus.GENERATING
            await db.commit()
            print("Reset report to GENERATING")

    # Skip evaluation if results already exist
    from app.models.evaluation import EvaluationResult
    async with async_session_factory() as db:
        eval_exists = (await db.execute(
            select(EvaluationResult).where(
                EvaluationResult.interview_attempt_id == attempt_id
            ).limit(1)
        )).scalar_one_or_none()

    if eval_exists:
        print("Evaluation results already exist, skipping EvaluationAgent")
    else:
        print("Running EvaluationAgent...")
        async with async_session_factory() as db:
            await run_evaluation(db, attempt_id)
        print("EvaluationAgent done")

    print("Running ReportAgent...")
    async with async_session_factory() as db:
        await generate_report(db, attempt_id)
    print("ReportAgent done")

    async with async_session_factory() as db:
        report = (await db.execute(
            select(InterviewReport).where(InterviewReport.interview_attempt_id == attempt_id)
        )).scalar_one_or_none()
        if report:
            print(f"Final report status: {report.report_status}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python rerun_report.py <attempt_id>")
        sys.exit(1)
    asyncio.run(main(sys.argv[1]))
