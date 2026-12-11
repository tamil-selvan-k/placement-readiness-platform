"""Identity models: app_user, user_role, student_profile, trainer_profile."""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    AccountStatus,
    ProfileStatus,
    ResumeExtractionStatus,
    UserRoleCode,
)


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    account_status: Mapped[AccountStatus] = mapped_column(
        sa.Enum(AccountStatus, name="account_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default=text("'ACTIVE'"),
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class UserRole(Base):
    __tablename__ = "user_role"
    __table_args__ = (
        UniqueConstraint("user_id", "role_code", "assigned_at", name="uq_user_role_user_code_at"),
        Index("ix_user_role_user_id_revoked_at", "user_id", "revoked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=False
    )
    role_code: Mapped[UserRoleCode] = mapped_column(
        sa.Enum(
            UserRoleCode, name="user_role_code", create_constraint=False, native_enum=False
        ),
        nullable=False,
    )
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    assigned_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )


class StudentProfile(Base):
    __tablename__ = "student_profile"
    __table_args__ = (
        Index("ix_student_profile_resume_file_asset_id", "resume_file_asset_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=False, unique=True
    )
    phone_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    profile_status: Mapped[ProfileStatus] = mapped_column(
        sa.Enum(
            ProfileStatus, name="profile_status", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default=text("'ACTIVE'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    resume_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    resume_data: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    resume_schema_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    resume_extraction_status: Mapped[ResumeExtractionStatus | None] = mapped_column(
        sa.Enum(
            ResumeExtractionStatus,
            name="resume_extraction_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=True,
    )
    resume_extraction_revision: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    resume_extraction_provider: Mapped[str | None] = mapped_column(
        String(80), nullable=True
    )
    resume_extraction_model_version: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )
    resume_extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_extracted_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    # resume_embedding: vector column deferred (pgvector integration)
    resume_embedding_model: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )


class TrainerProfile(Base):
    __tablename__ = "trainer_profile"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=False, unique=True
    )
    phone_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    profile_status: Mapped[ProfileStatus] = mapped_column(
        sa.Enum(
            ProfileStatus, name="profile_status", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default=text("'ACTIVE'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
