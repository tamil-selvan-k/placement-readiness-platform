"""Report models: interview_report, report_export, report_share_consent."""

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    ExportFormat,
    ExportScope,
    ExportStatus,
    ReportSnapshotStatus,
    ReportStatus,
)


class InterviewReport(Base):
    __tablename__ = "interview_report"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_attempt_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_attempt.id"), nullable=False
    )
    report_status: Mapped[ReportStatus] = mapped_column(
        sa.Enum(ReportStatus, name="report_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="PENDING",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    finalized_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    version_number: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    snapshot_status: Mapped[ReportSnapshotStatus] = mapped_column(
        sa.Enum(
            ReportSnapshotStatus,
            name="report_snapshot_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
        server_default="DRAFT",
    )
    report_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    generated_by_llm_run_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("llm_run.id"), nullable=True
    )
    content_sha256: Mapped[str | None] = mapped_column(sa.CHAR(64), nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "interview_attempt_id", "version_number",
            name="uq_interview_report_attempt_version",
        ),
        Index("ix_interview_report_status_created", "report_status", "created_at"),
        Index("ix_interview_report_llm_run", "generated_by_llm_run_id"),
    )


class ReportExport(Base):
    __tablename__ = "report_export"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    requested_by_user_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=False
    )
    export_scope: Mapped[ExportScope] = mapped_column(
        sa.Enum(ExportScope, name="export_scope", create_constraint=False, native_enum=False),
        nullable=False,
    )
    interview_report_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_report.id"), nullable=True
    )
    student_group_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("student_group.id"), nullable=True
    )
    institution_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    period_start: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    period_end: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    export_format: Mapped[ExportFormat] = mapped_column(
        sa.Enum(ExportFormat, name="export_format", create_constraint=False, native_enum=False),
        nullable=False,
    )
    export_status: Mapped[ExportStatus] = mapped_column(
        sa.Enum(ExportStatus, name="export_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="QUEUED",
    )
    file_asset_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    requested_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_report_export_user_requested", "requested_by_user_id", "requested_at"),
        Index("ix_report_export_report", "interview_report_id"),
        Index("ix_report_export_group_requested", "student_group_id", "requested_at"),
        Index("ix_report_export_inst_requested", "institution_id", "requested_at"),
        Index("ix_report_export_file", "file_asset_id"),
        Index("ix_report_export_scope_status", "export_scope", "export_status"),
    )


class ReportShareConsent(Base):
    __tablename__ = "report_share_consent"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_report_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("interview_report.id"), nullable=False
    )
    granted_by_user_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=False
    )
    trainer_profile_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("trainer_profile.id"), nullable=False
    )
    consent_status: Mapped[ConsentStatus] = mapped_column(
        sa.Enum(
            ConsentStatus, name="consent_status", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default="GRANTED",
    )
    granted_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    consent_scope: Mapped[ConsentScope] = mapped_column(
        sa.Enum(
            ConsentScope, name="consent_scope", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default="VIEW",
    )

    __table_args__ = (
        UniqueConstraint(
            "interview_report_id", "trainer_profile_id", "granted_at",
            name="uq_report_consent_report_trainer_granted",
        ),
        Index("ix_report_consent_user_status", "granted_by_user_id", "consent_status"),
        Index("ix_report_consent_trainer_status", "trainer_profile_id", "consent_status"),
    )
