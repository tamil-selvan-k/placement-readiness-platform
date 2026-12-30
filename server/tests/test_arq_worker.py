"""Reliability tests for the post-interview report pipeline."""

import pytest

from app.workers.arq_worker import _raise_for_phase_a_failures


def test_phase_a_failure_prevents_pipeline_from_finalizing_partial_report() -> None:
    """A failed specialist must fail the job so ARQ can retry it."""
    with pytest.raises(RuntimeError, match="Phase A analysis incomplete"):
        _raise_for_phase_a_failures(
            ["technical complete", RuntimeError("provider timeout"), "communication complete"],
            "attempt-123",
        )


def test_phase_a_success_allows_pipeline_to_continue() -> None:
    """No exception from Phase A means synthesis may proceed."""
    _raise_for_phase_a_failures(["technical", "experience", "communication"], "attempt-123")
