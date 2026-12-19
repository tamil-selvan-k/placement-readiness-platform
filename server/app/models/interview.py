"""Interview workflow models: assignments, attempts, questions, responses, events, coding."""

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    AssignmentStatus,
    AttemptStatus,
    CodingEventStatus,
    CodingExecutionStatus,
    CodingSubmissionStatus,
    DifficultyLevel,
    FailureCategory,
    FundingSource,
    InterviewEventCategory,
    InterviewQuestionSource,
    InterviewQuestionStatus,
    ResponseInputMode,
)


class InterviewAssignment(Base):
    """Participates in composite refs:
    - interview_assignment.(group_membership_id, session_enrollment_id) > group_membership.(id, session_enrollment_id) — P7.1
    - interview_attempt.(interview_assignment_id, student_profile_id) > interview_assignment.(id, student_profile_id) — P7.2
    """

    __tablename__ = "interview_assignment"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    session_enrollment_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("session_enrollment.id"), nullable=False
    )
    student_profile_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=False
    )
    # Composite Ref: (group_membership_id, session_enrollment_id) must match group_membership.(id, session_enrollment_id) — enforced in P7.1
    group_membership_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("group_membership.id"), nullable=True
    )
    assigned_by_trainer_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("trainer_profile.id"), nullable=False
    )
    configuration_overrides: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    assignment_status: Mapped[AssignmentStatus] = mapped_column(
        sa.Enum(AssignmentStatus, name="assignment_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ASSIGNED",
    )
    scheduled_start_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    scheduled_end_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    available_until: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_interview_assignment_enrollment_status", "session_enrollment_id", "assignment_status"),
        Index("ix_interview_assignment_group_membership_id", "group_membership_id"),
        Index("ix_interview_assignment_trainer_created", "assigned_by_trainer_id", "created_at"),
        UniqueConstraint("id", "student_profile_id", name="uq_interview_assignment_id_student"),
    )


class InterviewAttempt(Base):
    """Participates in composite ref:
    - interview_attempt.(interview_assignment_id, student_profile_id) > interview_assignment.(id, student_profile_id) — P7.2
    """

    __tablename__ = "interview_attempt"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_profile_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=False
    )
    # Composite Ref: (interview_assignment_id, student_profile_id) must match interview_assignment.(id, student_profile_id) — enforced in P7.2
    interview_assignment_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_assignment.id"), nullable=True
    )
    student_job_target_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("student_job_target.id"), nullable=True
    )
    interview_configuration_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_configuration.id"), nullable=False
    )
    resolved_configuration_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    funding_source: Mapped[FundingSource] = mapped_column(
        sa.Enum(FundingSource, name="funding_source", create_constraint=False, native_enum=False),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=text("1"))
    attempt_status: Mapped[AttemptStatus] = mapped_column(
        sa.Enum(AttemptStatus, name="attempt_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="CREATED",
    )
    started_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    first_question_delivered_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    failure_category: Mapped[FailureCategory | None] = mapped_column(
        sa.Enum(FailureCategory, name="failure_category", create_constraint=False, native_enum=False),
        nullable=True,
    )
    failure_confirmed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    plan_schema_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    plan_generated_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    configuration_revision: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    interview_plan_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    candidate_context_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    resume_file_asset_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    context_checkpoint: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        UniqueConstraint("interview_assignment_id", "attempt_number", name="uq_attempt_assignment_number"),
        Index("ix_interview_attempt_student_created", "student_profile_id", "created_at"),
        Index("ix_interview_attempt_job_target", "student_job_target_id"),
        Index("ix_interview_attempt_config", "interview_configuration_id"),
        Index("ix_interview_attempt_status_started", "attempt_status", "started_at"),
    )


class InterviewQuestion(Base):
    """Participates in composite refs:
    - interview_question.(question_bank_id, question_id) > question_bank_item.(question_bank_id, question_id) — P7.4
    - interview_event.(coding_interview_question_id, interview_attempt_id) > interview_question.(id, interview_attempt_id) — P8.7
    - interview_question.(parent_interview_question_id, interview_attempt_id) > interview_question.(id, interview_attempt_id) — P9.5
    """

    __tablename__ = "interview_question"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_attempt_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_attempt.id"), nullable=False
    )
    question_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("question.id"), nullable=True
    )
    # Composite Ref: (question_bank_id, question_id) must match question_bank_item.(question_bank_id, question_id) — enforced in P7.4
    question_bank_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("question_bank.id"), nullable=True
    )
    # Composite Ref: (parent_interview_question_id, interview_attempt_id) must match interview_question.(id, interview_attempt_id) — enforced in P9.5
    parent_interview_question_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_question.id"), nullable=True
    )
    source_type: Mapped[InterviewQuestionSource] = mapped_column(
        sa.Enum(InterviewQuestionSource, name="interview_question_source", create_constraint=False, native_enum=False),
        nullable=False,
    )
    question_text_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        sa.Enum(DifficultyLevel, name="difficulty_level", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="MEDIUM",
    )
    sequence_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    follow_up_index: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    is_mandatory: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=text("false")
    )
    question_status: Mapped[InterviewQuestionStatus] = mapped_column(
        sa.Enum(InterviewQuestionStatus, name="interview_question_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="PLANNED",
    )
    generated_by_llm_run_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("llm_run.id"), nullable=True
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    answered_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    section_code: Mapped[str] = mapped_column(String(80), nullable=False)
    coding_provider_problem_id: Mapped[str | None] = mapped_column(
        String(180), nullable=True
    )
    coding_problem_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    coding_language_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    coding_provider_request_id: Mapped[str | None] = mapped_column(
        String(180), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("interview_attempt_id", "sequence_number", name="uq_interview_question_attempt_seq"),
        Index("ix_interview_question_parent", "parent_interview_question_id"),
        Index("ix_interview_question_question_id", "question_id"),
        Index("ix_interview_question_bank_id", "question_bank_id"),
        Index("ix_interview_question_llm_run", "generated_by_llm_run_id"),
        UniqueConstraint("id", "interview_attempt_id", name="uq_interview_question_id_attempt"),
    )


class CandidateResponse(Base):
    """Participates in composite ref:
    - candidate_response.(supersedes_response_id, interview_question_id) > candidate_response.(id, interview_question_id) — P7.5
    """

    __tablename__ = "candidate_response"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_question_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_question.id"), nullable=False
    )
    revision_number: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    input_mode: Mapped[ResponseInputMode] = mapped_column(
        sa.Enum(ResponseInputMode, name="response_input_mode", create_constraint=False, native_enum=False),
        nullable=False,
    )
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_asset_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    response_language: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_final: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=text("false")
    )
    # Composite Ref: (supersedes_response_id, interview_question_id) must match candidate_response.(id, interview_question_id) — enforced in P7.5
    supersedes_response_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("candidate_response.id"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    submitted_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("interview_question_id", "revision_number", name="uq_candidate_response_question_rev"),
        Index("ix_candidate_response_question_final", "interview_question_id", "is_final"),
        Index("ix_candidate_response_audio", "audio_asset_id"),
        Index("ix_candidate_response_supersedes", "supersedes_response_id"),
        UniqueConstraint("id", "interview_question_id", name="uq_candidate_response_id_question"),
    )


class InterviewEvent(Base):
    """Participates in composite refs:
    - interview_event.(coding_interview_question_id, interview_attempt_id) > interview_question.(id, interview_attempt_id) — P8.7
    - interview_event.(coding_submission_id, coding_interview_question_id) > coding_submission.(id, interview_question_id) — P9.7
    """

    __tablename__ = "interview_event"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_attempt_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_attempt.id"), nullable=False
    )
    event_category: Mapped[InterviewEventCategory] = mapped_column(
        sa.Enum(InterviewEventCategory, name="interview_event_category", create_constraint=False, native_enum=False),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    occurred_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String(180), nullable=True, unique=True
    )
    event_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    # Composite Ref: (coding_submission_id, coding_interview_question_id) must match coding_submission.(id, interview_question_id) — enforced in P9.7
    coding_submission_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("coding_submission.id"), nullable=True
    )
    # Composite Ref: (coding_interview_question_id, interview_attempt_id) must match interview_question.(id, interview_attempt_id) — enforced in P8.7
    coding_interview_question_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_question.id"), nullable=True
    )
    provider_event_status: Mapped[CodingEventStatus | None] = mapped_column(
        sa.Enum(CodingEventStatus, name="coding_event_status", create_constraint=False, native_enum=False),
        nullable=True,
    )
    provider_processed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    provider_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_interview_event_attempt_occurred", "interview_attempt_id", "occurred_at"),
        Index("ix_interview_event_category_type_occurred", "event_category", "event_type", "occurred_at"),
    )


class CodingSubmission(Base):
    """Participates in composite ref:
    - interview_event.(coding_submission_id, coding_interview_question_id) > coding_submission.(id, interview_question_id) — P9.7
    """

    __tablename__ = "coding_submission"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_question_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_question.id"), nullable=False
    )
    revision_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    programming_language: Mapped[str] = mapped_column(String(80), nullable=False)
    source_code: Mapped[str] = mapped_column(Text, nullable=False)
    submission_status: Mapped[CodingSubmissionStatus] = mapped_column(
        sa.Enum(CodingSubmissionStatus, name="coding_submission_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="CREATED",
    )
    external_submission_id: Mapped[str | None] = mapped_column(
        String(180), nullable=True, unique=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    submitted_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("interview_question_id", "revision_number", name="uq_coding_submission_question_rev"),
        UniqueConstraint("id", "interview_question_id", name="uq_coding_submission_id_question"),
    )


class CodingExecutionResult(Base):
    __tablename__ = "coding_execution_result"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    coding_submission_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("coding_submission.id"), nullable=False
    )
    execution_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    execution_status: Mapped[CodingExecutionStatus] = mapped_column(
        sa.Enum(CodingExecutionStatus, name="coding_execution_status", create_constraint=False, native_enum=False),
        nullable=False,
    )
    passed_test_cases: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    total_test_cases: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    runtime_ms: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    memory_kb: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    compile_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    provider_result_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("coding_submission_id", "execution_number", name="uq_coding_exec_submission_number"),
        Index("ix_coding_exec_status_received", "execution_status", "received_at"),
    )
