"""Institution, membership, transfer, and trainer scope grant models."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    InstitutionStatus,
    MembershipSource,
    MembershipStatus,
    TrainerScopeRole,
    TrainerScopeType,
    TransferStatus,
)


class Institution(Base):
    __tablename__ = "institution"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    institution_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    institution_status: Mapped[InstitutionStatus] = mapped_column(
        sa.Enum(InstitutionStatus, name="institution_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class StudentInstitutionMembership(Base):
    __tablename__ = "student_institution_membership"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_profile_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=False
    )
    institution_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=False
    )
    student_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    starts_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    membership_status: Mapped[MembershipStatus] = mapped_column(
        sa.Enum(MembershipStatus, name="membership_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    membership_source: Mapped[MembershipSource] = mapped_column(
        sa.Enum(MembershipSource, name="membership_source", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="REGISTRATION",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("student_profile_id", "institution_id", "starts_at"),
        UniqueConstraint("institution_id", "student_number"),
        Index("ix_sim_institution_id_membership_status", "institution_id", "membership_status"),
    )


class InstitutionTransferRequest(Base):
    __tablename__ = "institution_transfer_request"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    from_membership_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_institution_membership.id"), nullable=False
    )
    target_institution_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    transfer_status: Mapped[TransferStatus] = mapped_column(
        sa.Enum(TransferStatus, name="transfer_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="PENDING",
    )
    submitted_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resulting_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("student_institution_membership.id"), nullable=True, unique=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_itr_from_membership_id_submitted_at", "from_membership_id", "submitted_at"),
        Index(
            "ix_itr_target_institution_id_transfer_status",
            "target_institution_id",
            "transfer_status",
        ),
    )


class TransferEvidence(Base):
    __tablename__ = "transfer_evidence"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    transfer_request_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("institution_transfer_request.id"), nullable=False
    )
    file_asset_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=False
    )
    evidence_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("transfer_request_id", "file_asset_id"),
        Index("ix_te_file_asset_id", "file_asset_id"),
    )


class TrainerScopeGrant(Base):
    __tablename__ = "trainer_scope_grant"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    trainer_profile_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("trainer_profile.id"), nullable=False
    )
    scope_type: Mapped[TrainerScopeType] = mapped_column(
        sa.Enum(TrainerScopeType, name="trainer_scope_type", create_constraint=False, native_enum=False),
        nullable=False,
    )
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    training_session_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("training_session.id"), nullable=True
    )
    student_group_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("student_group.id"), nullable=True
    )
    scope_role: Mapped[TrainerScopeRole] = mapped_column(
        sa.Enum(TrainerScopeRole, name="trainer_scope_role", create_constraint=False, native_enum=False),
        nullable=False,
    )
    staff_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    starts_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    ends_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    grant_status: Mapped[MembershipStatus] = mapped_column(
        sa.Enum(MembershipStatus, name="membership_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("trainer_profile_id", "institution_id", "starts_at"),
        UniqueConstraint("trainer_profile_id", "training_session_id", "starts_at"),
        UniqueConstraint("trainer_profile_id", "student_group_id", "starts_at"),
        Index("ix_tsg_institution_id_grant_status", "institution_id", "grant_status"),
        Index("ix_tsg_training_session_id_grant_status", "training_session_id", "grant_status"),
        Index("ix_tsg_student_group_id_grant_status", "student_group_id", "grant_status"),
        Index("ix_tsg_trainer_profile_id_grant_status", "trainer_profile_id", "grant_status"),
    )
