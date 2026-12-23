"""AI / LLM and transcription models: prompt templates, LLM runs, transcription jobs."""

from datetime import datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    AsyncStatus,
    LLMOperationType,
    LLMProvider,
    PromptStatus,
    TranscriptionProvider,
    TranscriptionStatus,
)


class PromptTemplate(Base):
    __tablename__ = "prompt_template"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    template_key: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    operation_type: Mapped[LLMOperationType] = mapped_column(
        sa.Enum(LLMOperationType, name="llm_operation_type", create_constraint=False, native_enum=False),
        nullable=False,
    )
    prompt_status: Mapped[PromptStatus] = mapped_column(
        sa.Enum(PromptStatus, name="prompt_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="DRAFT",
    )
    created_by_user_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    version_number: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    user_prompt_template: Mapped[str] = mapped_column(Text, nullable=False)
    variable_schema: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    output_schema: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("template_key", "version_number", name="uq_prompt_template_key_version"),
    )


class LLMRun(Base):
    __tablename__ = "llm_run"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    prompt_template_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("prompt_template.id"), nullable=False
    )
    operation_type: Mapped[LLMOperationType] = mapped_column(
        sa.Enum(LLMOperationType, name="llm_operation_type", create_constraint=False, native_enum=False),
        nullable=False,
    )
    interview_attempt_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_attempt.id"), nullable=True
    )
    candidate_response_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("candidate_response.id"), nullable=True
    )
    student_profile_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=True
    )
    job_description_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("job_description.id"), nullable=True
    )
    run_status: Mapped[AsyncStatus] = mapped_column(
        sa.Enum(AsyncStatus, name="async_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="QUEUED",
    )
    requested_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    result_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_llm_run_id: Mapped[str | None] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("llm_run.id", use_alter=True, name="fk_llm_run_parent"),
        nullable=True,
    )
    agent_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    messages_history: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        Index("ix_llm_run_attempt_op_requested", "interview_attempt_id", "operation_type", "requested_at"),
        Index("ix_llm_run_response_op_requested", "candidate_response_id", "operation_type", "requested_at"),
        Index("ix_llm_run_student_op_requested", "student_profile_id", "operation_type", "requested_at"),
        Index("ix_llm_run_jd_op_requested", "job_description_id", "operation_type", "requested_at"),
        Index("ix_llm_run_prompt_template", "prompt_template_id"),
        Index("ix_llm_run_status_requested", "run_status", "requested_at"),
    )


class LLMCallAttempt(Base):
    __tablename__ = "llm_call_attempt"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    llm_run_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("llm_run.id"), nullable=False
    )
    attempt_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    provider: Mapped[LLMProvider] = mapped_column(
        sa.Enum(LLMProvider, name="llm_provider", create_constraint=False, native_enum=False),
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(String(160), nullable=False)
    provider_request_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    attempt_status: Mapped[AsyncStatus] = mapped_column(
        sa.Enum(AsyncStatus, name="async_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="QUEUED",
    )
    input_tokens: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    cached_input_tokens: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    input_price_per_million: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(16, 8), nullable=True
    )
    output_price_per_million: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(16, 8), nullable=True
    )
    total_cost: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(16, 8), nullable=True
    )
    latency_ms: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    request_payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    response_payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    diagnostic_payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    request_file_asset_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    response_file_asset_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    request_sha256: Mapped[str | None] = mapped_column(sa.CHAR(64), nullable=True)
    response_sha256: Mapped[str | None] = mapped_column(sa.CHAR(64), nullable=True)
    redaction_version: Mapped[str | None] = mapped_column(String(80), nullable=True)

    __table_args__ = (
        UniqueConstraint("llm_run_id", "attempt_number", name="uq_llm_call_attempt_run_number"),
        UniqueConstraint("provider", "provider_request_id", name="uq_llm_call_attempt_provider_request"),
    )


class AgentToolCall(Base):
    __tablename__ = "agent_tool_call"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    llm_run_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("llm_run.id"), nullable=False
    )
    turn_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(120), nullable=False)
    input_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[AsyncStatus] = mapped_column(
        sa.Enum(AsyncStatus, name="async_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="RUNNING",
    )
    latency_ms: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_agent_tool_call_run_turn", "llm_run_id", "turn_number"),
    )


class TranscriptionJob(Base):
    __tablename__ = "transcription_job"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    candidate_response_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("candidate_response.id"), nullable=False, unique=True
    )
    provider: Mapped[TranscriptionProvider] = mapped_column(
        sa.Enum(TranscriptionProvider, name="transcription_provider", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="WHISPER",
    )
    model_name: Mapped[str] = mapped_column(
        String(120), nullable=False, server_default="whisper-large-v3"
    )
    transcription_status: Mapped[TranscriptionStatus] = mapped_column(
        sa.Enum(TranscriptionStatus, name="transcription_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="QUEUED",
    )
    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_language: Mapped[str | None] = mapped_column(String(32), nullable=True)
    overall_confidence: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(6, 5), nullable=True
    )
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    speech_analysis_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    speech_analysis_status: Mapped[AsyncStatus | None] = mapped_column(
        sa.Enum(AsyncStatus, name="async_status", create_constraint=False, native_enum=False),
        nullable=True,
    )
    speaking_rate_wpm: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(7, 2), nullable=True
    )
    long_pause_count: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    filler_word_count: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    clarity_score: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(5, 2), nullable=True
    )
    relevance_score: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(5, 2), nullable=True
    )
    transcription_completeness: Mapped[Decimal | None] = mapped_column(
        sa.Numeric(5, 2), nullable=True
    )
    speech_feedback: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    speech_analysis_model_version: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )
    speech_analysed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_transcription_job_status_created", "transcription_status", "created_at"),
    )


class TranscriptionAttempt(Base):
    __tablename__ = "transcription_attempt"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    transcription_job_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("transcription_job.id"), nullable=False
    )
    attempt_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    provider_request_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    attempt_status: Mapped[TranscriptionStatus] = mapped_column(
        sa.Enum(TranscriptionStatus, name="transcription_status", create_constraint=False, native_enum=False),
        nullable=False,
    )
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("transcription_job_id", "attempt_number", name="uq_transcription_attempt_job_number"),
    )
