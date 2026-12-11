"""Recommendation models: learning_resource, learning_resource_competency,
student_recommendation, recommendation_resource."""

import datetime as dt
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import DifficultyLevel, RecommendationStatus, ResourceType


class LearningResource(Base):
    __tablename__ = "learning_resource"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    resource_type: Mapped[ResourceType] = mapped_column(
        sa.Enum(ResourceType, name="resource_type", create_constraint=False, native_enum=False),
        nullable=False,
    )
    provider_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    resource_url: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty_level: Mapped[DifficultyLevel | None] = mapped_column(
        sa.Enum(
            DifficultyLevel, name="difficulty_level", create_constraint=False, native_enum=False
        ),
        nullable=True,
    )
    estimated_minutes: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default="true")
    # embedding vector — placeholder for pgvector integration
    # embedding: Mapped[...] = mapped_column(Vector(...), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index(
            "ix_learning_resource_type_diff_active",
            "resource_type", "difficulty_level", "is_active",
        ),
    )


class LearningResourceCompetency(Base):
    __tablename__ = "learning_resource_competency"

    learning_resource_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("learning_resource.id"), primary_key=True
    )
    competency_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("competency.id"), primary_key=True
    )
    relevance_weight: Mapped[float] = mapped_column(
        sa.Numeric(5, 2), nullable=False, server_default="1.0"
    )

    __table_args__ = (
        Index("ix_learning_resource_competency_comp", "competency_id"),
    )


class StudentRecommendation(Base):
    __tablename__ = "student_recommendation"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_profile_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=False
    )
    source_evaluation_result_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("evaluation_result.id"), nullable=True
    )
    competency_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("competency.id"), nullable=True
    )
    recommendation_text: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="3")
    recommendation_status: Mapped[RecommendationStatus] = mapped_column(
        sa.Enum(
            RecommendationStatus,
            name="recommendation_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
        server_default="ACTIVE",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    target_date: Mapped[dt.date | None] = mapped_column(sa.Date, nullable=True)
    dismissed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        Index(
            "ix_student_rec_profile_status_priority",
            "student_profile_id", "recommendation_status", "priority",
        ),
        Index("ix_student_rec_eval_result", "source_evaluation_result_id"),
        Index("ix_student_rec_competency", "competency_id"),
    )


class RecommendationResource(Base):
    __tablename__ = "recommendation_resource"

    student_recommendation_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("student_recommendation.id"), primary_key=True
    )
    learning_resource_id: Mapped[str] = mapped_column(
        sa.Uuid, ForeignKey("learning_resource.id"), primary_key=True
    )
    relevance_rank: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")

    __table_args__ = (
        UniqueConstraint(
            "student_recommendation_id", "relevance_rank",
            name="uq_rec_resource_rec_rank",
        ),
        Index("ix_rec_resource_learning", "learning_resource_id"),
    )
