"""Interview configuration domain models: job roles, technologies, competencies,
question banks, questions, rubrics, job descriptions, student job targets."""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    AsyncStatus,
    BankStatus,
    ConfigurationScope,
    ConfigurationStatus,
    DifficultyLevel,
    JobTargetStatus,
    QuestionBankScope,
    QuestionClassificationType,
    QuestionRelevance,
    QuestionStatus,
    QuestionType,
    RubricStatus,
)


class JobRole(Base):
    __tablename__ = "job_role"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    role_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    seniority_level: Mapped[str | None] = mapped_column(String(60), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class InterviewConfiguration(Base):
    __tablename__ = "interview_configuration"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    scope_type: Mapped[ConfigurationScope] = mapped_column(
        sa.Enum(ConfigurationScope, name="configuration_scope", create_constraint=False, native_enum=False),
        nullable=False,
    )
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    training_session_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("training_session.id"), nullable=True
    )
    parent_configuration_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_configuration.id"), nullable=True
    )
    configuration_status: Mapped[ConfigurationStatus] = mapped_column(
        sa.Enum(ConfigurationStatus, name="configuration_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    revision_number: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=text("1"))
    default_duration_minutes: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("30")
    )
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        sa.Enum(DifficultyLevel, name="difficulty_level", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="MEDIUM",
    )
    technical_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    communication_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    coding_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    system_design_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    behavioural_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    core_concepts_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    max_followups_per_question: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("5")
    )
    max_followups_per_section: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("15")
    )
    evaluation_rubric_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("evaluation_rubric.id"), nullable=False
    )
    technical_weight: Mapped[float] = mapped_column(
        sa.Numeric(5, 4), nullable=False, server_default=text("0.98")
    )
    communication_weight: Mapped[float] = mapped_column(
        sa.Numeric(5, 4), nullable=False, server_default=text("0.02")
    )
    behavioural_in_overall: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("false")
    )
    scoring_formula_version: Mapped[str] = mapped_column(
        String(80), nullable=False, server_default=text("'TECH_98_COMM_02_V1'")
    )
    question_distribution: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    additional_settings: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    schema_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_interview_configuration_scope", "scope_type", "institution_id", "training_session_id"),
        Index("ix_interview_configuration_institution_id", "institution_id"),
        Index("ix_interview_configuration_training_session_id", "training_session_id"),
        Index("ix_interview_configuration_parent_id", "parent_configuration_id"),
    )


class Technology(Base):
    __tablename__ = "technology"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    technology_key: Mapped[str] = mapped_column(String(140), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    parent_technology_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("technology.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_technology_parent_id", "parent_technology_id"),
    )


class CompetencyFramework(Base):
    __tablename__ = "competency_framework"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    job_role_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("job_role.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    version_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("job_role_id", "name", "version_number", name="uq_competency_framework_role_name_ver"),
    )


class Competency(Base):
    __tablename__ = "competency"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    competency_framework_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("competency_framework.id"), nullable=False
    )
    parent_competency_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("competency.id"), nullable=True
    )
    competency_code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sort_order: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=text("0"))

    __table_args__ = (
        UniqueConstraint("competency_framework_id", "competency_code", name="uq_competency_framework_code"),
        UniqueConstraint("id", "competency_framework_id", name="uq_competency_id_framework"),
        Index("ix_competency_parent_id", "parent_competency_id"),
    )


class CompetencyTechnology(Base):
    __tablename__ = "competency_technology"

    competency_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("competency.id"), primary_key=True
    )
    technology_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("technology.id"), primary_key=True
    )
    relevance_weight: Mapped[float] = mapped_column(
        sa.Numeric(5, 2), nullable=False, server_default=text("1.0")
    )

    __table_args__ = (
        Index("ix_competency_technology_tech_id", "technology_id"),
    )


class QuestionBank(Base):
    __tablename__ = "question_bank"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_role_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("job_role.id"), nullable=True
    )
    scope_type: Mapped[QuestionBankScope] = mapped_column(
        sa.Enum(QuestionBankScope, name="question_bank_scope", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="GLOBAL",
    )
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    bank_status: Mapped[BankStatus] = mapped_column(
        sa.Enum(BankStatus, name="bank_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="DRAFT",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    bank_key: Mapped[uuid.UUID] = mapped_column(sa.Uuid, nullable=False)
    version_number: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=text("1"))
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("bank_key", "version_number", name="uq_question_bank_key_version"),
        Index("ix_question_bank_institution_status", "institution_id", "bank_status"),
        Index("ix_question_bank_name_scope", "name", "scope_type"),
        Index("ix_question_bank_job_role_id", "job_role_id"),
    )


class Question(Base):
    __tablename__ = "question"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    question_key: Mapped[str] = mapped_column(String(140), nullable=False)
    question_status: Mapped[QuestionStatus] = mapped_column(
        sa.Enum(QuestionStatus, name="question_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="DRAFT",
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    version_number: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=text("1"))
    question_type: Mapped[QuestionType] = mapped_column(
        sa.Enum(QuestionType, name="question_type", create_constraint=False, native_enum=False),
        nullable=False,
    )
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        sa.Enum(DifficultyLevel, name="difficulty_level", create_constraint=False, native_enum=False),
        nullable=False,
    )
    expected_answer_criteria: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    common_misconceptions: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    reference_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_duration_seconds: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    # embedding vector — pgvector integration deferred
    embedding_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("question_key", "version_number", name="uq_question_key_version"),
        Index("ix_question_type_difficulty", "question_type", "difficulty_level"),
    )


class QuestionBankItem(Base):
    """Participates in composite ref:
    - interview_question.(question_bank_id, question_id) > question_bank_item.(question_bank_id, question_id) — P7.4
    """

    __tablename__ = "question_bank_item"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    question_bank_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("question_bank.id"), nullable=False
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("question.id"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("false")
    )
    selection_weight: Mapped[float] = mapped_column(
        sa.Numeric(7, 4), nullable=False, server_default=text("1.0")
    )

    __table_args__ = (
        UniqueConstraint("question_bank_id", "question_id", name="uq_question_bank_item_bank_question"),
        UniqueConstraint("question_bank_id", "sort_order", name="uq_question_bank_item_bank_sort"),
        Index("ix_question_bank_item_question_id", "question_id"),
    )


class QuestionClassification(Base):
    __tablename__ = "question_classification"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("question.id"), nullable=False
    )
    classification_type: Mapped[QuestionClassificationType] = mapped_column(
        sa.Enum(
            QuestionClassificationType,
            name="question_classification_type",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
    )
    competency_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("competency.id"), nullable=True
    )
    technology_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("technology.id"), nullable=True
    )
    coverage_weight: Mapped[float | None] = mapped_column(sa.Numeric(5, 2), nullable=True)
    relevance: Mapped[QuestionRelevance | None] = mapped_column(
        sa.Enum(QuestionRelevance, name="question_relevance", create_constraint=False, native_enum=False),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("question_id", "competency_id", name="uq_question_classification_competency"),
        UniqueConstraint("question_id", "technology_id", name="uq_question_classification_technology"),
        Index("ix_question_classification_competency_id", "competency_id"),
        Index("ix_question_classification_technology_id", "technology_id"),
    )


class EvaluationRubric(Base):
    __tablename__ = "evaluation_rubric"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    job_role_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("job_role.id"), nullable=True
    )
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    rubric_status: Mapped[RubricStatus] = mapped_column(
        sa.Enum(RubricStatus, name="rubric_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="DRAFT",
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    revision_number: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    evaluation_logic_version: Mapped[str] = mapped_column(
        String(80), nullable=False, server_default=text("'RUBRIC_LOGIC_V1'")
    )
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    dimensions: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)

    __table_args__ = (
        Index("ix_evaluation_rubric_job_role_status", "job_role_id", "rubric_status"),
        Index("ix_evaluation_rubric_institution_status", "institution_id", "rubric_status"),
    )


class StudentJobTarget(Base):
    __tablename__ = "student_job_target"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_profile_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=False
    )
    job_role_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("job_role.id"), nullable=False
    )
    job_description_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("job_description.id"), nullable=True
    )
    target_status: Mapped[JobTargetStatus] = mapped_column(
        sa.Enum(JobTargetStatus, name="job_target_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="ACTIVE",
    )
    is_primary: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_student_job_target_profile_created", "student_profile_id", "created_at"),
        Index("ix_student_job_target_profile_role_created", "student_profile_id", "job_role_id", "created_at"),
        Index("ix_student_job_target_jd_id", "job_description_id"),
        Index("ix_student_job_target_job_role_id", "job_role_id"),
    )


class JobDescription(Base):
    __tablename__ = "job_description"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("file_asset.id"), nullable=True
    )
    title: Mapped[str | None] = mapped_column(String(220), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    analysis_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    analysis_status: Mapped[AsyncStatus | None] = mapped_column(
        sa.Enum(AsyncStatus, name="async_status", create_constraint=False, native_enum=False),
        nullable=True,
    )
    analysis_provider: Mapped[str | None] = mapped_column(String(80), nullable=True)
    analysis_model_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    analysis_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_started_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    analysis_completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    analysis_result: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)

    __table_args__ = (
        Index("ix_job_description_file_asset_id", "file_asset_id"),
        Index("ix_job_description_uploaded_by", "uploaded_by_user_id"),
    )
