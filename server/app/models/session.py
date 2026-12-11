"""Session, group, enrollment, and scheduling models."""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    AccessStatus,
    AttendanceStatus,
    EntitlementType,
    GroupStatus,
    ImportStatus,
    KeyStatus,
    MembershipStatus,
    RedemptionContext,
    ScheduleStatus,
    ScheduleType,
    SessionStatus,
)


class TrainingSession(Base):
    __tablename__ = "training_session"
    __table_args__ = (
        Index("ix_training_session_inst_status", "institution_id", "session_status"),
        Index("ix_training_session_inst_name", "institution_id", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    institution_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    session_status: Mapped[SessionStatus] = mapped_column(
        sa.Enum(SessionStatus, name="session_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    timezone: Mapped[str] = mapped_column(
        String(80), nullable=False, server_default="Asia/Kolkata"
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class StudentGroup(Base):
    """Participates in composite ref: session_schedule.(student_group_id, training_session_id) > student_group.(id, training_session_id) — P4.6"""

    __tablename__ = "student_group"
    __table_args__ = (
        UniqueConstraint("training_session_id", "name", name="uq_student_group_session_name"),
        UniqueConstraint("id", "training_session_id", name="uq_student_group_id_session"),
        Index("ix_student_group_session_status", "training_session_id", "group_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    training_session_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("training_session.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_status: Mapped[GroupStatus] = mapped_column(
        sa.Enum(GroupStatus, name="group_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    access_starts_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    access_ends_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    access_status: Mapped[AccessStatus] = mapped_column(
        sa.Enum(AccessStatus, name="access_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="SCHEDULED",
    )


class SessionEnrollment(Base):
    __tablename__ = "session_enrollment"
    __table_args__ = (
        UniqueConstraint(
            "training_session_id",
            "student_institution_membership_id",
            "enrolled_at",
            name="uq_session_enrollment_session_membership_enrolled",
        ),
        UniqueConstraint("id", "training_session_id", name="uq_session_enrollment_id_session"),
        UniqueConstraint(
            "source_import_job_id",
            "source_row_number",
            name="uq_session_enrollment_import_row",
        ),
        Index(
            "ix_session_enrollment_session_status",
            "training_session_id",
            "membership_status",
        ),
        Index(
            "ix_session_enrollment_membership",
            "student_institution_membership_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    training_session_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("training_session.id"), nullable=False
    )
    student_institution_membership_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_institution_membership.id"), nullable=False
    )
    membership_status: Mapped[MembershipStatus] = mapped_column(
        sa.Enum(
            MembershipStatus,
            name="membership_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
        server_default="ACTIVE",
    )
    enrolled_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    source_import_job_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("student_import_job.id"), nullable=True
    )
    source_row_number: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)


class GroupMembership(Base):
    """Participates in composite refs:
    - group_membership.(joined_via_key_id, student_group_id) > temporary_group_key.(id, student_group_id) — P4.3
    - interview_assignment.(group_membership_id, session_enrollment_id) > group_membership.(id, session_enrollment_id) — P7.1
    """

    __tablename__ = "group_membership"
    __table_args__ = (
        UniqueConstraint(
            "student_group_id",
            "session_enrollment_id",
            "joined_at",
            name="uq_group_membership_group_enrollment_joined",
        ),
        UniqueConstraint("id", "student_group_id", name="uq_group_membership_id_group"),
        UniqueConstraint(
            "id", "session_enrollment_id", name="uq_group_membership_id_enrollment"
        ),
        Index(
            "ix_group_membership_enrollment_status",
            "session_enrollment_id",
            "membership_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_group_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_group.id"), nullable=False
    )
    session_enrollment_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("session_enrollment.id"), nullable=False
    )
    membership_status: Mapped[MembershipStatus] = mapped_column(
        sa.Enum(
            MembershipStatus,
            name="membership_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
        server_default="ACTIVE",
    )
    joined_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    left_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    access_override_starts_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    access_override_ends_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    access_override_status: Mapped[AccessStatus | None] = mapped_column(
        sa.Enum(AccessStatus, name="access_status", create_constraint=False, native_enum=False),
        nullable=True,
    )
    # Composite Ref: (joined_via_key_id, student_group_id) must match temporary_group_key.(id, student_group_id) — enforced in P4.3
    joined_via_key_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("temporary_group_key.id"), nullable=True
    )
    redemption_context: Mapped[RedemptionContext | None] = mapped_column(
        sa.Enum(
            RedemptionContext,
            name="redemption_context",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=True,
    )
    redemption_idempotency_key: Mapped[str | None] = mapped_column(
        String(160), nullable=True, unique=True
    )
    redeemed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )


class TemporaryGroupKey(Base):
    """Participates in composite ref: group_membership.(joined_via_key_id, student_group_id) > temporary_group_key.(id, student_group_id) — P4.3"""

    __tablename__ = "temporary_group_key"
    __table_args__ = (
        UniqueConstraint("id", "student_group_id", name="uq_temporary_group_key_id_group"),
        Index(
            "ix_temporary_group_key_group_status_expires",
            "student_group_id",
            "key_status",
            "expires_at",
        ),
        Index(
            "ix_temporary_group_key_trainer_status",
            "issued_by_trainer_id",
            "key_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_group_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_group.id"), nullable=False
    )
    issued_by_trainer_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("trainer_profile.id"), nullable=False
    )
    key_hash: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    key_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    valid_from: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    redemption_limit: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    redemption_count: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    key_status: Mapped[KeyStatus] = mapped_column(
        sa.Enum(KeyStatus, name="key_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class StudentAccountEntitlement(Base):
    __tablename__ = "student_account_entitlement"
    __table_args__ = (
        UniqueConstraint(
            "student_profile_id",
            "entitlement_type",
            "starts_at",
            name="uq_student_account_entitlement_profile_type_starts",
        ),
        UniqueConstraint(
            "id",
            "student_profile_id",
            "entitlement_type",
            name="uq_student_account_entitlement_id_profile_type",
        ),
        Index(
            "ix_student_account_entitlement_profile_status_ends",
            "student_profile_id",
            "access_status",
            "ends_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_profile_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=False
    )
    entitlement_type: Mapped[EntitlementType] = mapped_column(
        sa.Enum(
            EntitlementType,
            name="entitlement_type",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    access_status: Mapped[AccessStatus] = mapped_column(
        sa.Enum(AccessStatus, name="access_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class SessionSchedule(Base):
    """Participates in composite ref: session_schedule.(student_group_id, training_session_id) > student_group.(id, training_session_id) — P4.6"""

    __tablename__ = "session_schedule"
    __table_args__ = (
        Index(
            "ix_session_schedule_session_starts",
            "training_session_id",
            "starts_at",
        ),
        Index("ix_session_schedule_group_starts", "student_group_id", "starts_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    training_session_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("training_session.id"), nullable=False
    )
    # Composite Ref: (student_group_id, training_session_id) must match student_group.(id, training_session_id) — enforced in P4.6
    student_group_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("student_group.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    schedule_type: Mapped[ScheduleType] = mapped_column(
        sa.Enum(
            ScheduleType, name="schedule_type", create_constraint=False, native_enum=False
        ),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    ends_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    schedule_status: Mapped[ScheduleStatus] = mapped_column(
        sa.Enum(
            ScheduleStatus, name="schedule_status", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default="SCHEDULED",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class ScheduleAttendee(Base):
    __tablename__ = "schedule_attendee"
    __table_args__ = (
        UniqueConstraint(
            "session_schedule_id",
            "session_enrollment_id",
            name="uq_schedule_attendee_schedule_enrollment",
        ),
        Index(
            "ix_schedule_attendee_enrollment_status",
            "session_enrollment_id",
            "attendance_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    session_schedule_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("session_schedule.id"), nullable=False
    )
    session_enrollment_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("session_enrollment.id"), nullable=False
    )
    attendance_status: Mapped[AttendanceStatus] = mapped_column(
        sa.Enum(
            AttendanceStatus,
            name="attendance_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
        server_default="EXPECTED",
    )
    joined_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    marked_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    marked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class StudentImportJob(Base):
    __tablename__ = "student_import_job"
    __table_args__ = (
        Index(
            "ix_student_import_job_session_created",
            "training_session_id",
            "created_at",
        ),
        Index(
            "ix_student_import_job_group_created",
            "student_group_id",
            "created_at",
        ),
        Index("ix_student_import_job_uploaded_file", "uploaded_file_asset_id"),
        Index(
            "ix_student_import_job_trainer_created",
            "created_by_trainer_id",
            "created_at",
        ),
        Index(
            "ix_student_import_job_status_created",
            "import_status",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    training_session_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("training_session.id"), nullable=False
    )
    student_group_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("student_group.id"), nullable=True
    )
    uploaded_file_asset_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=False
    )
    created_by_trainer_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("trainer_profile.id"), nullable=False
    )
    import_status: Mapped[ImportStatus] = mapped_column(
        sa.Enum(
            ImportStatus, name="import_status", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default="UPLOADED",
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(160), nullable=False, unique=True
    )
    total_rows: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    succeeded_rows: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    failed_rows: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    started_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    error_report_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    result_summary: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
