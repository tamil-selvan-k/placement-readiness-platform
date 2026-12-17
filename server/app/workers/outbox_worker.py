"""Transactional outbox background worker.

Polls ``outbox_event`` rows where ``published_at IS NULL``, publishes the
event payload to Redis pub/sub channel ``events:{event_type}``, then marks
the row as published.

The worker is started via ``asyncio.create_task`` inside the app lifespan
and stopped on shutdown via task cancellation.
"""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.audit import OutboxEvent

log = logging.getLogger(__name__)

# Tuning constants
_POLL_INTERVAL_SECONDS: int = 5
_BATCH_SIZE: int = 50
_MAX_ATTEMPTS: int = 5

# Back-off: delay (seconds) = BASE_DELAY * 2 ** attempt_count
_BASE_DELAY_SECONDS: int = 10


async def _process_batch(redis: aioredis.Redis) -> None:
    """Fetch and publish one batch of pending outbox events."""
    async with async_session_factory() as db:
        try:
            await _process_batch_in_session(db, redis)
        except Exception as exc:  # noqa: BLE001
            log.exception("Outbox worker: batch processing error: %s", exc)
            await db.rollback()


async def _process_batch_in_session(db: AsyncSession, redis: aioredis.Redis) -> None:
    """Inner batch logic — runs inside a managed session."""
    now = datetime.now(UTC)
    result = await db.execute(
        select(OutboxEvent)
        .where(
            OutboxEvent.published_at.is_(None),
            (OutboxEvent.next_attempt_at.is_(None))
            | (OutboxEvent.next_attempt_at <= now),
            OutboxEvent.attempt_count < _MAX_ATTEMPTS,
        )
        .limit(_BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    events = list(result.scalars())

    if not events:
        return

    published_count = 0
    failed_count = 0

    for event in events:
        channel = f"events:{event.event_type}"
        message = json.dumps(
            {
                "event_type": event.event_type,
                "aggregate_type": event.aggregate_type,
                "aggregate_id": str(event.aggregate_id),
                "payload": event.payload,
                "occurred_at": event.occurred_at.isoformat(),
                "idempotency_key": event.idempotency_key,
            }
        )
        try:
            await redis.publish(channel, message)
            event.published_at = now
            event.attempt_count += 1
            published_count += 1
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "Outbox worker: failed to publish event %s (%s): %s",
                event.id,
                event.event_type,
                exc,
            )
            event.attempt_count += 1
            event.last_error = str(exc)
            delay = _BASE_DELAY_SECONDS * (2 ** event.attempt_count)
            event.next_attempt_at = now + timedelta(seconds=delay)
            failed_count += 1

    await db.commit()
    if published_count or failed_count:
        log.info(
            "Outbox worker: published=%d failed=%d",
            published_count,
            failed_count,
        )


async def run_outbox_worker() -> None:
    """Main poll loop — runs until ``asyncio.CancelledError`` is raised."""
    from app.dependencies import _get_redis_pool

    redis = _get_redis_pool()
    log.info("Outbox worker started (poll interval=%ds)", _POLL_INTERVAL_SECONDS)

    while True:
        try:
            await _process_batch(redis)
        except asyncio.CancelledError:
            log.info("Outbox worker stopping")
            break
        except Exception as exc:  # noqa: BLE001
            log.exception("Outbox worker unexpected error: %s", exc)

        try:
            await asyncio.sleep(_POLL_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            log.info("Outbox worker stopping")
            break
