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
    """POST the scan result, raising when all in-process retries fail.

    The caller persists the scan result in the outbox payload before delivery.
    A failed callback therefore remains retryable without rescanning the object.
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
                if resp.status_code in (200, 404):
                    # 404 means the asset was deleted; no state remains to update.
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

    raise RuntimeError(
        f"scan-result callback failed after {len(_CALLBACK_RETRY_DELAYS) + 1} attempts "
        f"for asset_id={asset_id}"
    )


# ---------------------------------------------------------------------------
# Asset scan
# ---------------------------------------------------------------------------


async def _scan_asset(asset_id: str, object_key: str) -> Any:
    """Download and scan an object, returning the result without delivering it.

    S3 download and CPU-bound scanning run outside the event loop. Callback
    delivery is deliberately separate so its failure cannot trigger a rescan.
    """
    del asset_id  # The callback is handled by the outbox processor.
    filename = object_key.rsplit("/", 1)[-1]
    backend = get_storage_backend()
    data: bytes = await backend.download(object_key)
    scanner = MagicBytesScanner()
    return await asyncio.to_thread(scanner.scan, data, filename)

# ---------------------------------------------------------------------------
# Batch polling
# ---------------------------------------------------------------------------


async def _process_batch_in_session(db: AsyncSession) -> None:
    """Process pending scan events and durably retry callback delivery.

    The scan result is stored in the outbox payload before the HTTP callback.
    If callback delivery fails, later polls retry the cached result instead of
    rescanning the object. scan_processed_at is set only after the callback
    succeeds (or the asset is confirmed gone with HTTP 404).
    """
    now = datetime.now(UTC)
    result = await db.execute(
        select(OutboxEvent)
        .where(
            OutboxEvent.event_type == "file.uploaded",
            OutboxEvent.scan_processed_at.is_(None),
            (OutboxEvent.next_attempt_at.is_(None))
            | (OutboxEvent.next_attempt_at <= now),
        )
        .limit(_BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    events = list(result.scalars())

    if not events:
        return

    for event in events:
        payload = dict(event.payload or {})
        asset_id = payload.get("asset_id")
        object_key = payload.get("object_key")

        if not asset_id or not object_key:
            log.warning(
                "scan_worker: missing asset_id or object_key in event %s — marking processed",
                event.id,
            )
            event.scan_processed_at = now
            event.attempt_count += 1
            continue

        try:
            uuid.UUID(str(asset_id))
        except (ValueError, TypeError, AttributeError):
            log.warning(
                "scan_worker: invalid UUID asset_id=%r in event %s — marking processed",
                asset_id,
                event.id,
            )
            event.scan_processed_at = now
            event.attempt_count += 1
            continue

        cached_result = payload.get("_av_scan_result")
        if not (
            isinstance(cached_result, dict)
            and cached_result.get("status") in {"CLEAN", "QUARANTINED", "FAILED"}
        ):
            if event.attempt_count >= _MAX_SCAN_ATTEMPTS:
                cached_result = {
                    "status": "FAILED",
                    "reason": "Scan failed after max retries",
                    "callback_attempt_count": 0,
                }
            else:
                try:
                    scan_result = await _scan_asset(str(asset_id), str(object_key))
                    cached_result = {
                        "status": scan_result.status,
                        "reason": scan_result.reason,
                        "callback_attempt_count": 0,
                    }
                    event.attempt_count += 1
                except Exception as exc:  # noqa: BLE001
                    event.attempt_count += 1
                    event.last_error = str(exc)
                    delay = _BASE_DELAY_SECONDS * (2 ** event.attempt_count)
                    event.next_attempt_at = now + timedelta(seconds=delay)
                    log.warning(
                        "scan_worker: scan failed for asset_id=%s (attempt %d/%d): %s",
                        asset_id,
                        event.attempt_count,
                        _MAX_SCAN_ATTEMPTS,
                        exc,
                    )
                    if event.attempt_count < _MAX_SCAN_ATTEMPTS:
                        continue
                    log.error(
                        "scan_worker: max scan attempts (%d) reached for asset_id=%s",
                        _MAX_SCAN_ATTEMPTS,
                        asset_id,
                    )
                    cached_result = {
                        "status": "FAILED",
                        "reason": "Scan failed after max retries",
                        "callback_attempt_count": 0,
                    }

            # Persist the result in JSONB before attempting the external callback.
            payload["_av_scan_result"] = cached_result
            event.payload = payload

        try:
            await _post_scan_result(
                str(asset_id),
                str(cached_result["status"]),
                cached_result.get("reason"),
            )
        except Exception as exc:  # noqa: BLE001
            callback_attempt_count = int(cached_result.get("callback_attempt_count", 0)) + 1
            cached_result["callback_attempt_count"] = callback_attempt_count
            payload["_av_scan_result"] = cached_result
            event.payload = payload
            event.last_error = f"callback delivery failed: {exc}"
            delay = _BASE_DELAY_SECONDS * (2 ** min(callback_attempt_count, 8))
            event.next_attempt_at = now + timedelta(seconds=delay)
            log.error(
                "scan_worker: callback remains pending for asset_id=%s; retry %d scheduled: %s",
                asset_id,
                callback_attempt_count,
                exc,
            )
            continue

        event.scan_processed_at = now
        event.next_attempt_at = None
        event.last_error = None
        log.info(
            "scan_worker: scan result delivered for asset_id=%s status=%s",
            asset_id,
            cached_result["status"],
        )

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
