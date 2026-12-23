"""Interview memory models: structured memory and episodic Q&A history."""

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InterviewStructuredMemory(Base):
    """Tracks high-level interview observations per attempt.

    Rows are upserted after each LLM turn so the interviewer accumulates
    knowledge across questions without re-reading all prior Q&A pairs.

    No foreign-key constraint on interview_attempt_id — created via
    Base.metadata.create_all at startup so no migration dependency.
    """

    __tablename__ = "interview_structured_memory"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_attempt_id: Mapped[str] = mapped_column(
        sa.Uuid, nullable=False, unique=True
    )
    # JSON arrays — each element is a plain string
    covered_topics: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    strengths: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    weaknesses: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    misconceptions: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    unresolved_topics: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    avoid_repeat: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_interview_structured_memory_attempt_id", "interview_attempt_id"),
    )


class InterviewEpisodicMemory(Base):
    """Stores individual Q&A pairs for an interview attempt.

    Plain JSONB is used for key_claims — no pgvector required.
    Rows are appended after each candidate response and queried by
    sequence_number to retrieve the N most recent exchanges.

    No foreign-key constraint on interview_attempt_id — created via
    Base.metadata.create_all at startup so no migration dependency.
    """

    __tablename__ = "interview_episodic_memory"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    interview_attempt_id: Mapped[str] = mapped_column(
        sa.Uuid, nullable=False
    )
    sequence_number: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    section_code: Mapped[str] = mapped_column(String(80), nullable=False, server_default="INTRODUCTION")
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    # Important things the candidate claimed / said in this exchange
    key_claims: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    recorded_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_interview_episodic_memory_attempt_id", "interview_attempt_id"),
        Index("ix_interview_episodic_memory_attempt_seq", "interview_attempt_id", "sequence_number"),
    )
