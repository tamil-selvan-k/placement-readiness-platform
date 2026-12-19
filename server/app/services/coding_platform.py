"""Coding platform adapter (Phase 9.7).

Provides a provider-agnostic interface to a coding judge/platform.
Adapters:
  - MockCodingAdapter (default): returns deterministic fixture data, no external calls.

CodingPlatformService creates CodingSubmission + CodingExecutionResult rows on
submit and get_result respectively.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.enums import CodingExecutionStatus, CodingSubmissionStatus
from app.models.interview import CodingExecutionResult, CodingSubmission
from app.schemas.ai import CodingProblem, CodingResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Adapter protocol
# ---------------------------------------------------------------------------


class BaseCodingAdapter(Protocol):
    """Protocol (interface) for coding platform adapters."""

    async def get_problem(
        self, role: str, difficulty: str, category: str
    ) -> CodingProblem:
        """Return a coding problem for the given role/difficulty/category."""
        ...

    async def submit_code(
        self, problem_id: str, language: str, source_code: str
    ) -> str:
        """Submit source code and return an external submission ID."""
        ...

    async def get_result(self, submission_id: str) -> CodingResult:
        """Fetch the result of a previously submitted solution."""
        ...


# ---------------------------------------------------------------------------
# Mock adapter (default) — deterministic fixture data
# ---------------------------------------------------------------------------


class MockCodingAdapter:
    """Deterministic mock adapter for local/test environments."""

    _PROBLEM_TITLE = "Two Sum"
    _PROBLEM_DESC = (
        "Given an array of integers *nums* and an integer *target*, return indices "
        "of the two numbers such that they add up to *target*. "
        "You may assume that each input would have exactly one solution, and you may "
        "not use the same element twice. You can return the answer in any order."
    )

    async def get_problem(
        self, role: str, difficulty: str, category: str
    ) -> CodingProblem:
        return CodingProblem(
            id=f"mock-{role}-{difficulty}-{category}",
            title=self._PROBLEM_TITLE,
            description=self._PROBLEM_DESC,
            difficulty=difficulty,
            category=category,
            examples=[
                {
                    "input": "nums = [2, 7, 11, 15], target = 9",
                    "output": "[0, 1]",
                    "explanation": "nums[0] + nums[1] == 9",
                }
            ],
            constraints=["2 <= nums.length <= 10^4", "-10^9 <= nums[i] <= 10^9"],
        )

    async def submit_code(
        self, problem_id: str, language: str, source_code: str
    ) -> str:
        return f"mock-sub-{uuid.uuid4()}"

    async def get_result(self, submission_id: str) -> CodingResult:
        return CodingResult(
            submission_id=submission_id,
            status="ACCEPTED",
            passed_test_cases=5,
            total_test_cases=5,
            runtime_ms=42,
            memory_kb=14336,
        )


# ---------------------------------------------------------------------------
# Platform service
# ---------------------------------------------------------------------------


class CodingPlatformService:
    """High-level coding platform service: delegates to an adapter and
    persists CodingSubmission / CodingExecutionResult rows."""

    def __init__(self, adapter: BaseCodingAdapter) -> None:
        self._adapter = adapter

    @classmethod
    def from_settings(cls, settings: Settings) -> "CodingPlatformService":
        """Factory: create the appropriate adapter from settings."""
        if settings.CODING_PLATFORM_PROVIDER == "mock":
            return cls(MockCodingAdapter())
        raise ValueError(
            f"Unknown coding platform provider: {settings.CODING_PLATFORM_PROVIDER}"
        )

    async def get_problem(
        self, role: str, difficulty: str, category: str
    ) -> CodingProblem:
        """Return a coding problem for the given parameters."""
        return await self._adapter.get_problem(role, difficulty, category)

    async def submit_code(
        self,
        db: AsyncSession,
        problem_id: str,
        language: str,
        source_code: str,
        question_id: uuid.UUID,
        attempt_id: uuid.UUID,
    ) -> str:
        """Submit code, create a CodingSubmission row, and return the external ID.

        Args:
            db: database session.
            problem_id: external problem identifier.
            language: programming language (e.g. "python").
            source_code: candidate's source code.
            question_id: InterviewQuestion.id for linking.
            attempt_id: InterviewAttempt.id for context (used in idempotency key).

        Returns:
            External submission ID string.
        """
        # Determine revision number
        rev_result = await db.execute(
            select(CodingSubmission).where(
                CodingSubmission.interview_question_id == question_id
            )
        )
        existing = list(rev_result.scalars().all())
        revision_number = len(existing) + 1

        idempotency_key = f"coding-{attempt_id}-{question_id}-{revision_number}"

        submission = CodingSubmission(
            id=str(uuid.uuid4()),
            interview_question_id=question_id,
            revision_number=revision_number,
            programming_language=language,
            source_code=source_code,
            submission_status=CodingSubmissionStatus.SUBMITTED,
            idempotency_key=idempotency_key,
            submitted_at=datetime.now(UTC),
        )
        db.add(submission)
        await db.flush()

        try:
            external_id = await self._adapter.submit_code(problem_id, language, source_code)
            submission.external_submission_id = external_id
            await db.commit()
            logger.info(
                "Coding submission created: question_id=%s external_id=%s",
                question_id,
                external_id,
            )
            return external_id

        except Exception:
            submission.submission_status = CodingSubmissionStatus.FAILED
            await db.commit()
            raise

    async def get_result(
        self,
        db: AsyncSession,
        submission_id: str,
        coding_submission_db_id: uuid.UUID | None = None,
    ) -> CodingResult:
        """Fetch result, create a CodingExecutionResult row, and return the result.

        Args:
            db: database session.
            submission_id: external submission ID.
            coding_submission_db_id: optional internal CodingSubmission.id.
        """
        result = await self._adapter.get_result(submission_id)

        if coding_submission_db_id is not None:
            # Determine execution number
            exec_result = await db.execute(
                select(CodingExecutionResult).where(
                    CodingExecutionResult.coding_submission_id == coding_submission_db_id
                )
            )
            existing_execs = list(exec_result.scalars().all())
            execution_number = len(existing_execs) + 1

            try:
                exec_status = CodingExecutionStatus(result.status)
            except ValueError:
                exec_status = CodingExecutionStatus.SYSTEM_ERROR

            execution = CodingExecutionResult(
                id=str(uuid.uuid4()),
                coding_submission_id=coding_submission_db_id,
                execution_number=execution_number,
                execution_status=exec_status,
                passed_test_cases=result.passed_test_cases,
                total_test_cases=result.total_test_cases,
                runtime_ms=result.runtime_ms,
                memory_kb=result.memory_kb,
                compile_error=result.compile_error,
                output_summary=result.output_summary,
                provider_result_id=submission_id,
                received_at=datetime.now(UTC),
            )
            db.add(execution)
            await db.commit()

        return result
