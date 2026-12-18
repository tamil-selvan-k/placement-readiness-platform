"""Internal-only endpoints — not exposed to end users.

These routes are called by in-process background workers (e.g. the scan worker)
via HTTP loopback.  They MUST NOT be reachable from the public internet — guard
at the network/firewall/reverse-proxy level.

No authentication is required because:
- Only localhost can reach these endpoints (network isolation).
- The scan worker calls back to AV_INTERNAL_BASE_URL which is validated to be
  a loopback address at startup (see config.py _validate_av_internal_base_url).
"""

from __future__ import annotations

import logging
import uuid as _uuid_module

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.config import get_settings
from app.database import async_session_factory
from app.models.enums import FileScanStatus, FileUploadStatus
from app.models.file import FileAsset


async def _require_internal_secret(
    x_internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
) -> None:
    """Guard internal endpoints with a shared secret.

    INTERNAL_API_SECRET must always be set (config.py raises ValueError at startup
    if it is empty in production; in development it is auto-generated).
    Callers must supply the correct X-Internal-Token header.
    """
    settings = get_settings()
    if not settings.INTERNAL_API_SECRET:
        # Should not reach here: config.py raises at startup if secret is empty
        # outside of test environments.  Fail closed just in case.
        raise HTTPException(
            status_code=503,
            detail="Internal authentication is not configured on this server",
        )
    if x_internal_token != settings.INTERNAL_API_SECRET:
        raise HTTPException(status_code=401, detail="Invalid internal token")


router = APIRouter(
    prefix="/internal",
    tags=["internal"],
    dependencies=[Depends(_require_internal_secret)],
)
log = logging.getLogger(__name__)


class ScanResultRequest(BaseModel):
    """Body for POST /internal/files/{asset_id}/scan-result."""

    status: str  # "CLEAN" | "QUARANTINED" | "FAILED"
    reason: str | None = None


@router.post("/files/{asset_id}/scan-result", status_code=200)
async def post_scan_result(
    asset_id: str,
    body: ScanResultRequest,
) -> dict[str, str]:
    """Update the scan_status of a FileAsset.

    - CLEAN / QUARANTINED / FAILED → updates scan_status accordingly.
    - QUARANTINED also sets upload_status = FAILED (no QUARANTINED upload status exists).
    - Idempotent: calling twice with the same terminal status returns 200 silently.
    - Returns 404 if the asset is not found (worker will not retry on 404).
    """
    from app.exceptions import NotFoundError

    # Validate UUID format
    try:
        asset_uuid = _uuid_module.UUID(asset_id)
    except ValueError as exc:
        raise NotFoundError("FileAsset", asset_id) from exc

    # Validate status value
    try:
        new_scan_status = FileScanStatus(body.status)
    except ValueError:
        # Return 422 implicitly via FastAPI validation — but catch here for a
        # friendlier message since status is a plain str field.
        from app.exceptions import ValidationError

        raise ValidationError(
            f"Invalid scan status '{body.status}'. "
            "Must be one of CLEAN, QUARANTINED, FAILED."
        ) from None

    async with async_session_factory() as db:
        result = await db.execute(
            sa.select(FileAsset).where(
                FileAsset.id == asset_uuid,
                FileAsset.deleted_at.is_(None),
            )
        )
        asset = result.scalar_one_or_none()
        if asset is None:
            raise NotFoundError("FileAsset", asset_id)

        # Idempotency rules (first terminal result wins):
        #
        # 1. Same terminal status received again → 200 no-op (idempotent retry).
        # 2. CLEAN/QUARANTINED already set, contradictory status received → 409
        #    (first result wins; never overwrite a definitive scan outcome).
        # 3. FAILED + new CLEAN/QUARANTINED → 200 overwrite (recovery: scan
        #    eventually succeeded after an earlier failure was recorded).
        # 4. PENDING → accept and write normally.
        terminal_statuses = {FileScanStatus.CLEAN, FileScanStatus.QUARANTINED, FileScanStatus.FAILED}
        definitive_statuses = {FileScanStatus.CLEAN, FileScanStatus.QUARANTINED}

        # Rule 1: same terminal status → idempotent skip
        if asset.scan_status == new_scan_status and asset.scan_status in terminal_statuses:
            log.debug(
                "scan_result: asset %s already has scan_status=%s — idempotent skip",
                asset_id,
                new_scan_status,
            )
            return {"result": "ok", "scan_status": str(asset.scan_status.value)}

        # Rule 2: definitive status already set, contradictory new status → 409
        if asset.scan_status in definitive_statuses and new_scan_status != asset.scan_status:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Scan already completed with status {asset.scan_status.value!r}; "
                    f"cannot overwrite with {new_scan_status.value!r}"
                ),
            )

        # Rule 3: FAILED recovery (new_scan_status is CLEAN/QUARANTINED) — fall through.
        # Rule 4: PENDING — fall through.

        asset.scan_status = new_scan_status

        if new_scan_status == FileScanStatus.QUARANTINED:
            # No QUARANTINED value in FileUploadStatus — use FAILED as the
            # appropriate "blocked" terminal state so the file cannot be served.
            asset.upload_status = FileUploadStatus.FAILED
            log.warning(
                "scan_result: asset %s quarantined — reason: %s",
                asset_id,
                body.reason or "(no reason)",
            )
        elif new_scan_status == FileScanStatus.FAILED:
            log.error(
                "scan_result: asset %s scan FAILED — reason: %s",
                asset_id,
                body.reason or "(no reason)",
            )
        else:
            log.info("scan_result: asset %s is CLEAN", asset_id)

        await db.commit()

    return {"result": "ok", "scan_status": str(new_scan_status.value)}
