"""Evaluation models: evaluation_result, evaluation_dimension_result, evaluation_evidence."""

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import EvaluationStatus, EvaluationType, EvidenceType


class EvaluationResult(Base):
    __tablename__ = "evaluation_result"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_attempt_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_attempt.id"), nullable=False
    )
    evaluation_type: Mapped[EvaluationType] = mapped_column(
        sa.Enum(EvaluationType, name="evaluation_type", create_constraint=False, native_enum=False),
        nullable=False,
    )
    evaluation_rubric_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("evaluation_rubric.id"), nullable=True
    )
    revision_number: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    score: Mapped[float | None] = mapped_column(sa.Numeric(5, 2), nullable=True)
    evaluation_status: Mapped[EvaluationStatus] = mapped_column(
        sa.Enum(
            EvaluationStatus, name="evaluation_status", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default="QUEUED",
    )
    confidence: Mapped[float | None] = mapped_column(sa.Numeric(5, 4), nullable=True)
    insufficiency_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    rubric_revision_number: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default="1"
    )
    rubric_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "interview_attempt_id", "evaluation_type", "revision_number",
            name="uq_eval_result_attempt_type_rev",
        ),
        Index("ix_eval_result_status_created", "evaluation_status", "created_at"),
        Index("ix_eval_result_rubric", "evaluation_rubric_id"),
    )


class EvaluationDimensionResult(Base):
    __tablename__ = "evaluation_dimension_result"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    evaluation_result_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("evaluation_result.id"), nullable=False
    )
    score: Mapped[float | None] = mapped_column(sa.Numeric(5, 2), nullable=True)
    max_score: Mapped[float] = mapped_column(
        sa.Numeric(5, 2), nullable=False, server_default="100"
    )
    confidence: Mapped[float | None] = mapped_column(sa.Numeric(5, 4), nullable=True)
    evaluation_status: Mapped[EvaluationStatus] = mapped_column(
        sa.Enum(
            EvaluationStatus,
            name="evaluation_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
    )
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    insufficiency_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    dimension_code_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "evaluation_result_id", "dimension_code_snapshot",
            name="uq_eval_dim_result_dim_code",
        ),
    )


class EvaluationEvidence(Base):
    __tablename__ = "evaluation_evidence"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    evaluation_dimension_result_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("evaluation_dimension_result.id"), nullable=False
    )
    candidate_response_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("candidate_response.id"), nullable=True
    )
    transcription_job_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("transcription_job.id"), nullable=True
    )
    coding_execution_result_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("coding_execution_result.id"), nullable=True
    )
    interview_event_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_event.id"), nullable=True
    )
    file_asset_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    evidence_type: Mapped[EvidenceType] = mapped_column(
        sa.Enum(EvidenceType, name="evidence_type", create_constraint=False, native_enum=False),
        nullable=False,
    )
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_offset_ms: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    end_offset_ms: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_eval_evidence_dim_created", "evaluation_dimension_result_id", "created_at"),
        Index("ix_eval_evidence_response", "candidate_response_id"),
        Index("ix_eval_evidence_transcription", "transcription_job_id"),
        Index("ix_eval_evidence_coding", "coding_execution_result_id"),
        Index("ix_eval_evidence_event", "interview_event_id"),
        Index("ix_eval_evidence_file", "file_asset_id"),
    )
