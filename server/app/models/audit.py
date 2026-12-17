"""Audit models: audit_log, outbox_event."""

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    institution_id: Mapped[str | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    event_name: Mapped[str] = mapped_column(String(140), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(sa.Uuid, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    before_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    after_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
    # inet simplified to text for portability
    actor_ip: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_audit_log_institution_occurred", "institution_id", "occurred_at"),
        Index("ix_audit_log_entity_occurred", "entity_type", "entity_id", "occurred_at"),
        Index("ix_audit_log_actor_occurred", "actor_user_id", "occurred_at"),
    )


class OutboxEvent(Base):
    __tablename__ = "outbox_event"

    id: Mapped[str] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    aggregate_type: Mapped[str] = mapped_column(String(100), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(sa.Uuid, nullable=False)
    event_type: Mapped[str] = mapped_column(String(140), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    scan_processed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_outbox_published_next", "published_at", "next_attempt_at"),
        Index("ix_outbox_aggregate_occurred", "aggregate_type", "aggregate_id", "occurred_at"),
        Index("ix_outbox_scan_pending", "event_type", "scan_processed_at", "next_attempt_at"),
    )
