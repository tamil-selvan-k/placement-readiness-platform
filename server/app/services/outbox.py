"""Transactional outbox publisher.

Inserts domain events into the ``outbox_event`` table within the same DB
transaction as the state-changing operation.  A background worker
(:mod:`app.workers.outbox_worker`) polls the table and publishes to Redis.

The insert uses ``INSERT ... ON CONFLICT DO NOTHING`` on ``idempotency_key``
so that callers supplying a deterministic key (e.g. ``"file.uploaded:{id}"``)
are protected against duplicate-request or retry scenarios: the second INSERT
silently becomes a no-op instead of raising an IntegrityError.

Usage::

    await OutboxPublisher.publish(
        db=db,
        event_type="interview.completed",
        payload={"attempt_id": str(attempt.id), "student_id": str(attempt.student_profile_id)},
        entity_id=str(attempt.id),
        aggregate_type="interview_attempt",
        idempotency_key="interview.completed:" + str(attempt.id),  # deterministic
    )
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)


class OutboxPublisher:
    """Append-only transactional outbox writer.

    Never raises — errors are logged and swallowed so callers are unaffected.
    Uses ``ON CONFLICT DO NOTHING`` on ``idempotency_key`` so duplicate calls
    with the same key are safe no-ops at the DB level.
    """

    @staticmethod
    async def publish(
        db: AsyncSession,
        event_type: str,
        payload: dict[str, Any],
        entity_id: str | None = None,
        aggregate_type: str = "domain_event",
        idempotency_key: str | None = None,
    ) -> None:
        """Insert an outbox_event row using ON CONFLICT DO NOTHING.

        Args:
            db: Active async SQLAlchemy session (must be in an open transaction).
            event_type: Logical event name, e.g. ``"interview.completed"``.
            payload: Arbitrary JSON-serialisable dict stored as JSONB.
            entity_id: UUID of the primary entity (optional; becomes aggregate_id).
            aggregate_type: Logical aggregate name (defaults to ``"domain_event"``).
            idempotency_key: Caller-supplied key; auto-generated UUID4 if absent.
                             Use a deterministic key (e.g. ``f"event.type:{id}"``)
                             to make duplicate calls safe no-ops.
        """
        try:
            from app.models.audit import OutboxEvent

            agg_id: uuid.UUID = uuid.UUID(entity_id) if entity_id else uuid.uuid4()
            idem_key = idempotency_key or str(uuid.uuid4())

            stmt = (
                pg_insert(OutboxEvent)
                .values(
                    aggregate_type=aggregate_type,
                    aggregate_id=agg_id,
                    event_type=event_type,
                    payload=payload,
                    idempotency_key=idem_key,
                    occurred_at=datetime.now(UTC),
                )
                .on_conflict_do_nothing(index_elements=["idempotency_key"])
            )
            await db.execute(stmt)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "OutboxPublisher.publish failed — event_type=%s entity_id=%s: %s",
                event_type,
                entity_id,
                exc,
            )
