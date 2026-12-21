"""Tests that all models import cleanly and are registered on Base.metadata."""

import subprocess
import sys
from pathlib import Path

import pytest

from app.database import Base

SERVER_DIR = Path(__file__).parent.parent  # tests/ -> server/


def test_all_models_import_without_errors() -> None:
    """Importing app.models should not raise."""
    import app.models  # noqa: F401


def test_table_count() -> None:
    """The schema defines exactly 64 tables (61 from SRS + agent_tool_call from Phase 10 + 2 memory tables)."""
    # Force model registration
    import app.models  # noqa: F401

    tables = Base.metadata.tables
    assert len(tables) == 64, f"Expected 64 tables, got {len(tables)}: {sorted(tables.keys())}"


def test_expected_tables_present() -> None:
    """Spot-check critical tables exist in metadata."""
    import app.models  # noqa: F401

    tables = set(Base.metadata.tables.keys())
    expected = {
        "app_user",
        "user_role",
        "student_profile",
        "trainer_profile",
        "institution",
        "student_institution_membership",
        "institution_transfer_request",
        "transfer_evidence",
        "file_asset",
        "training_session",
        "student_group",
        "session_enrollment",
        "group_membership",
        "temporary_group_key",
        "student_account_entitlement",
        "session_schedule",
        "schedule_attendee",
        "student_import_job",
        "job_role",
        "interview_configuration",
        "technology",
        "competency_framework",
        "competency",
        "competency_technology",
        "question_bank",
        "question",
        "question_bank_item",
        "question_classification",
        "evaluation_rubric",
        "student_job_target",
        "job_description",
        "student_credit_wallet",
        "credit_policy_version",
        "credit_allocation_batch",
        "credit_transaction",
        "credit_request",
        "interview_assignment",
        "interview_attempt",
        "interview_question",
        "candidate_response",
        "interview_event",
        "coding_submission",
        "coding_execution_result",
        "prompt_template",
        "llm_run",
        "llm_call_attempt",
        "transcription_job",
        "transcription_attempt",
        "evaluation_result",
        "evaluation_dimension_result",
        "evaluation_evidence",
        "learning_resource",
        "learning_resource_competency",
        "student_recommendation",
        "recommendation_resource",
        "interview_report",
        "report_export",
        "report_share_consent",
        "audit_log",
        "outbox_event",
        "trainer_scope_grant",
    }
    assert expected.issubset(tables), f"Missing tables: {expected - tables}"


def test_enum_count() -> None:
    """The schema defines 65 enum types (plus FileUploadStatus added in v1.3.1)."""
    import enum
    import inspect

    from app.models import enums

    _base_names = {"StrEnum", "Enum", "IntEnum", "Flag", "IntFlag"}
    enum_classes = [
        name
        for name, obj in inspect.getmembers(enums)
        if inspect.isclass(obj) and issubclass(obj, enum.Enum) and name not in _base_names
    ]
    assert len(enum_classes) == 66, f"Expected 66 enums, got {len(enum_classes)}"


# --- Alembic offline SQL generation test (Gap 7.2) ---


def test_alembic_offline_sql_generation() -> None:
    """Running 'alembic upgrade head --sql' (offline mode) should produce valid SQL output."""
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        capture_output=True,
        text=True,
        cwd=SERVER_DIR,
    )
    # The command should succeed (exit code 0)
    assert result.returncode == 0, (
        f"alembic upgrade head --sql failed (rc={result.returncode}).\n"
        f"stdout: {result.stdout[:500]}\nstderr: {result.stderr[:500]}"
    )
    # The output should contain SQL statements
    sql_output = result.stdout
    assert len(sql_output) > 0, "No SQL output generated"
    # Should contain at least one CREATE TABLE statement
    assert "CREATE TABLE" in sql_output.upper(), (
        f"Expected CREATE TABLE in SQL output, got: {sql_output[:300]}"
    )


# --- DB session lifecycle test (Gap 7.3) ---


@pytest.mark.asyncio
async def test_get_async_session_creates_and_tears_down() -> None:
    """get_async_session() should yield a session and close it after the generator exits."""
    from unittest.mock import AsyncMock, MagicMock, patch

    from app.database import get_async_session

    mock_session = AsyncMock()
    mock_session.close = AsyncMock()

    # async_session_factory() returns a context manager (not a coroutine).
    # We need a regular MagicMock whose __call__ returns an async context manager.
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)

    mock_factory = MagicMock(return_value=mock_ctx)

    with patch("app.database.async_session_factory", mock_factory):
        gen = get_async_session()
        session = await gen.__anext__()
        assert session is mock_session

        # Exhaust the generator -- this triggers the context manager exit (cleanup)
        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()

    # Verify the factory was called and the context manager was entered/exited
    mock_factory.assert_called_once()
    mock_ctx.__aenter__.assert_called_once()
    mock_ctx.__aexit__.assert_called_once()
