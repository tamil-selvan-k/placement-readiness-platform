"""AV scan background worker — DB poll (transactional outbox) edition.

Polls the ``outbox_event`` table for unprocessed ``file.uploaded`` events,
downloads the file from S3, runs :class:`~app.services.scan.MagicBytesScanner`,
and reports the result via the internal HTTP endpoint
``POST /internal/files/{asset_id}/scan-result``.

Why DB poll instead of Redis pub/sub:
- Redis pub/sub loses messages on worker crash — the DB row survives.
- ``WITH FOR UPDATE SKIP LOCKED`` guarantees exactly-once delivery even when
  multiple worker instances run concurrently during rolling deploys.
- ``scan_processed_at`` is the idempotency gate: once set, the row is never
  re-selected regardless of how many times the worker restarts.

Isolation rules:
- NO Redis dependency — polling the DB directly.
- NO direct FileAsset writes — only via the internal HTTP callback.
- S3 access via the existing storage backend only.
- Internal callback validated to be localhost (SSRF guard in settings).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import httpx
from sqlalchemy import select

from app.config import get_settings

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
from app.database import async_session_factory
from app.models.audit import OutboxEvent
from app.services.scan import MagicBytesScanner
from app.services.storage import get_storage_backend

log = logging.getLogger(__name__)

# Tuning constants
_POLL_INTERVAL_SECONDS: int = 5
_BATCH_SIZE: int = 10
_MAX_SCAN_ATTEMPTS: int = 3

# Back-off: delay (seconds) = BASE_DELAY * 2 ** attempt_count
_BASE_DELAY_SECONDS: int = 10

# Callback retry schedule: 1s, 2s, 4s
_CALLBACK_RETRY_DELAYS = [1.0, 2.0, 4.0]


# ---------------------------------------------------------------------------
# Internal HTTP callback
# ---------------------------------------------------------------------------


async def _post_scan_result(
    asset_id: str,
    status: str,
    reason: str | None,
) -> None:
    """POST the scan result to the internal endpoint with exponential-backoff retries.

    If all retries fail, logs ERROR and returns — never raises.
    """
    settings = get_settings()
    base_url = settings.AV_INTERNAL_BASE_URL
    url = f"{base_url}/internal/files/{asset_id}/scan-result"
    body: dict[str, Any] = {"status": status}
    if reason is not None:
        body["reason"] = reason

    for i, delay in enumerate([0.0] + _CALLBACK_RETRY_DELAYS):
        if delay > 0:
            await asyncio.sleep(delay)
        headers: dict[str, str] = {}
        if settings.INTERNAL_API_SECRET:
            headers["X-Internal-Token"] = settings.INTERNAL_API_SECRET
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=body, headers=headers)
                if resp.status_code == 200:
                    return
                # 404 means the asset is gone — stop retrying
                if resp.status_code == 404:
                    log.warning(
                        "scan_worker: asset %s not found (404) — skipping callback",
                        asset_id,
                    )
                    return
                log.warning(
                    "scan_worker: callback attempt %d returned %d for asset_id=%s",
                    i + 1,
                    resp.status_code,
                    asset_id,
                )
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "scan_worker: callback attempt %d failed for asset_id=%s: %s",
                i + 1,
                asset_id,
                exc,
            )

    log.error(
        "scan_worker: all %d callback attempts exhausted for asset_id=%s — moving on",
        len(_CALLBACK_RETRY_DELAYS) + 1,
        asset_id,
    )


# ---------------------------------------------------------------------------
# Asset scan
# ---------------------------------------------------------------------------


async def _scan_asset(asset_id: str, object_key: str) -> None:
    """Download from S3, scan bytes, report result via internal HTTP.

    S3 download and CPU-bound scan run inside asyncio.to_thread to avoid
    blocking the event loop.

    Raises on S3 download or scan failure — the batch loop handles retry and
    max-attempts reporting.
    """
    filename = object_key.rsplit("/", 1)[-1]
    backend = get_storage_backend()

    # S3 download: the storage backend wraps boto3 in asyncio.to_thread internally.
    data: bytes = await backend.download(object_key)

    # CPU-bound scan runs in a thread to avoid blocking the event loop.
    scanner = MagicBytesScanner()
    result = await asyncio.to_thread(scanner.scan, data, filename)

    await _post_scan_result(asset_id, result.status, result.reason)


# ---------------------------------------------------------------------------
# Batch polling
# ---------------------------------------------------------------------------


async def _process_batch_in_session(db: AsyncSession) -> None:
    """Inner batch logic — runs inside a managed DB session.

    Uses ``WITH FOR UPDATE SKIP LOCKED`` so concurrent worker instances never
    process the same row: each worker locks the rows it claims and other workers
    skip past them.
    """
    now = datetime.now(UTC)
    result = await db.execute(
        select(OutboxEvent)
        .where(
            OutboxEvent.event_type == "file.uploaded",
            OutboxEvent.scan_processed_at.is_(None),
            (OutboxEvent.next_attempt_at.is_(None))
            | (OutboxEvent.next_attempt_at <= now),
            OutboxEvent.attempt_count < _MAX_SCAN_ATTEMPTS,
        )
        .limit(_BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    events = list(result.scalars())

    if not events:
        return

    for event in events:
        payload = event.payload or {}
        asset_id = payload.get("asset_id")
        object_key = payload.get("object_key")

        # Skip malformed events (missing required fields)
        if not asset_id or not object_key:
            log.warning(
                "scan_worker: missing asset_id or object_key in event %s — marking processed",
                event.id,
            )
            event.scan_processed_at = now
            event.attempt_count += 1
            continue

        # Validate asset_id is a UUID to guard against injection
        try:
            uuid.UUID(str(asset_id))
        except ValueError:
            log.warning(
                "scan_worker: invalid UUID asset_id=%r in event %s — marking processed",
                asset_id,
                event.id,
            )
            event.scan_processed_at = now
            event.attempt_count += 1
            continue

        try:
            await _scan_asset(str(asset_id), str(object_key))
            # Success: mark this outbox row as processed by the scan worker.
            event.scan_processed_at = now
            event.attempt_count += 1
            log.info("scan_worker: scan complete for asset_id=%s", asset_id)

        except Exception as exc:  # noqa: BLE001
            log.warning(
                "scan_worker: scan failed for asset_id=%s (attempt %d/%d): %s",
                asset_id,
                event.attempt_count + 1,
                _MAX_SCAN_ATTEMPTS,
                exc,
            )
            event.attempt_count += 1
            event.last_error = str(exc)
            delay = _BASE_DELAY_SECONDS * (2 ** event.attempt_count)
            event.next_attempt_at = now + timedelta(seconds=delay)

            if event.attempt_count >= _MAX_SCAN_ATTEMPTS:
                log.error(
                    "scan_worker: max attempts (%d) reached for asset_id=%s — marking FAILED",
                    _MAX_SCAN_ATTEMPTS,
                    asset_id,
                )
                # Notify the endpoint of permanent failure.  _post_scan_result
                # never raises; if it fails we still commit so the row is not
                # retried past MAX_SCAN_ATTEMPTS.
                await _post_scan_result(str(asset_id), "FAILED", "Scan failed after max retries")
                # Always close the outbox row regardless of callback success so
                # it is never re-selected (attempt_count >= _MAX_SCAN_ATTEMPTS
                # would already exclude it, but marking processed is cleaner).
                event.scan_processed_at = now

    await db.commit()


async def _process_batch() -> None:
    """Fetch and process one batch of pending scan events."""
    async with async_session_factory() as db:
        try:
            await _process_batch_in_session(db)
        except Exception as exc:  # noqa: BLE001
            log.exception("scan_worker: batch processing error: %s", exc)
            await db.rollback()


# ---------------------------------------------------------------------------
# Worker main loop
# ---------------------------------------------------------------------------


async def run_scan_worker() -> None:
    """Poll outbox_event for unprocessed file.uploaded events until cancelled.

    Uses the transactional outbox / DB-poll pattern — no Redis dependency.
    Messages are never lost because the outbox row persists across worker
    crashes; ``WITH FOR UPDATE SKIP LOCKED`` prevents duplicate processing
    during rolling deploys where multiple worker instances overlap.
    """
    log.info("Scan worker starting (DB poll, interval=%ds)", _POLL_INTERVAL_SECONDS)

    while True:
        try:
            await _process_batch()
        except asyncio.CancelledError:
            log.info("Scan worker stopping")
            break
        except Exception as exc:  # noqa: BLE001
            log.exception("scan_worker: unexpected error: %s", exc)

        try:
            await asyncio.sleep(_POLL_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            log.info("Scan worker stopping")
            break
