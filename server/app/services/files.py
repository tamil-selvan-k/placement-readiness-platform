"""File asset service: upload, presign, confirm, and store metadata."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.enums import FileScanStatus, FileUploadStatus
from app.models.file import FileAsset
from app.services.storage import (
    get_storage_backend,
    new_object_key,
)

# Max file size: 50 MB
MAX_FILE_SIZE = 50 * 1024 * 1024
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/csv",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "image/jpeg",
    "image/png",
    "image/webp",
    "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


# ---------------------------------------------------------------------------
# Presigned-upload flow (new)
# ---------------------------------------------------------------------------


async def create_presign(
    db: AsyncSession,
    filename: str,
    mime_type: str,
    uploaded_by_user_id: uuid.UUID,
    size_bytes: int | None = None,
) -> tuple[FileAsset, str]:
    """Create a FileAsset (PENDING) and return a presigned PUT URL.

    Returns (asset, upload_url).  For the local backend the returned
    upload_url contains a placeholder ``__ASSET_ID__`` which is replaced
    with the real asset id before returning to the caller.
    """
    from app.exceptions import ValidationError

    if mime_type not in ALLOWED_MIME_TYPES:
        raise ValidationError(f"MIME type '{mime_type}' is not allowed")

    settings = get_settings()

    if size_bytes is not None and size_bytes > settings.AV_MAX_FILE_BYTES:
        raise ValidationError(
            f"Requested file size {size_bytes} exceeds the maximum allowed "
            f"{settings.AV_MAX_FILE_BYTES} bytes"
        )
    backend = get_storage_backend()
    expires_in = settings.S3_PRESIGN_EXPIRY_SECONDS
    expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)

    object_key = new_object_key(filename)
    upload_url = await backend.presign_put(object_key, mime_type, expires_in)

    asset = FileAsset(
        uploaded_by_user_id=uploaded_by_user_id,
        storage_provider=backend.provider_name,
        bucket_name=backend.bucket,
        object_key=object_key,
        original_filename=filename,
        mime_type=mime_type,
        size_bytes=size_bytes or 0,
        upload_status=FileUploadStatus.PENDING,
        scan_status=FileScanStatus.PENDING,
        presign_expires_at=expires_at,
        created_at=datetime.now(UTC),
    )
    db.add(asset)
    await db.flush()
    await db.commit()
    await db.refresh(asset)

    return asset, upload_url


async def confirm_upload(
    db: AsyncSession,
    asset: FileAsset,
    size_bytes: int | None = None,
) -> FileAsset:
    """Mark a PENDING asset as UPLOADED.

    For S3 backend we verify the object exists; for local we trust the
    caller (the server itself wrote the bytes in PUT /files/{id}/content).
    """
    from app.exceptions import NotFoundError, ValidationError

    if asset.upload_status != FileUploadStatus.PENDING:
        raise ValidationError(
            f"Asset {asset.id} is in status {asset.upload_status!r}, expected PENDING"
        )

    # Reject confirms that arrive after the presign window has closed.
    # S3 would already refuse the PUT at the URL level, but the local backend
    # and any retry path must enforce this explicitly so stale presigns can't
    # silently transition an asset to UPLOADED.
    if asset.presign_expires_at is not None and datetime.now(UTC) > asset.presign_expires_at:
        raise ValidationError(
            f"Presign for asset {asset.id} expired at {asset.presign_expires_at.isoformat()}"
        )

    backend = get_storage_backend()
    if backend.provider_name == "s3":
        # head() verifies the object exists AND returns ContentLength in one round-trip.
        meta = await backend.head(asset.object_key)
        if not meta["exists"]:
            raise NotFoundError(f"Object not found in S3: {asset.object_key}")
        # Use S3's reported size unless the caller explicitly overrides.
        # Use `is not None` not truthiness — ContentLength of 0 is valid.
        if size_bytes is None and meta["size_bytes"] is not None:
            size_bytes = int(meta["size_bytes"])

    asset.upload_status = FileUploadStatus.UPLOADED
    asset.scan_status = FileScanStatus.PENDING
    if size_bytes is not None:
        asset.size_bytes = size_bytes

    # Insert outbox event in the same transaction (transactional outbox pattern).
    # The scan worker polls this table directly (DB-poll pattern, no Redis pub/sub).
    # Deterministic idempotency_key ensures that if confirm_upload() is called
    # twice for the same asset (network retry, duplicate request), the second
    # INSERT is silently ignored via ON CONFLICT DO NOTHING.
    from app.services.outbox import OutboxPublisher

    await OutboxPublisher.publish(
        db=db,
        event_type="file.uploaded",
        payload={"asset_id": str(asset.id), "object_key": asset.object_key},
        entity_id=str(asset.id),
        aggregate_type="file_asset",
        idempotency_key=f"file.uploaded:{asset.id}",
    )

    await db.commit()
    await db.refresh(asset)
    return asset


async def mark_processing(db: AsyncSession, asset: FileAsset) -> FileAsset:
    asset.upload_status = FileUploadStatus.PROCESSING
    await db.commit()
    return asset


async def mark_processed(db: AsyncSession, asset: FileAsset) -> FileAsset:
    asset.upload_status = FileUploadStatus.PROCESSED
    await db.commit()
    return asset


async def mark_failed(db: AsyncSession, asset: FileAsset) -> FileAsset:
    asset.upload_status = FileUploadStatus.FAILED
    await db.commit()
    return asset


async def get_download_url(asset: FileAsset) -> str | None:
    """Return a presigned GET URL, or None if not yet uploaded or quarantined.

    VULN-09 fix: Only serve files whose AV scan has completed with CLEAN status.
    Files with PENDING or FAILED scan status are blocked.
    """
    if asset.upload_status not in (
        FileUploadStatus.UPLOADED,
        FileUploadStatus.PROCESSING,
        FileUploadStatus.PROCESSED,
    ):
        return None
    # Never hand out a download URL for a quarantined (AV-flagged) file.
    if asset.scan_status == FileScanStatus.QUARANTINED:
        return None
    # VULN-09 fix: Gate download on scan_status == CLEAN.
    # Return None (no URL) rather than raising — callers that need an error
    # message (e.g. single-file GET) check for None and surface it themselves.
    if asset.scan_status in (FileScanStatus.PENDING, FileScanStatus.FAILED):
        return None
    settings = get_settings()
    backend = get_storage_backend()
    url = await backend.presign_get(asset.object_key, settings.S3_PRESIGN_EXPIRY_SECONDS)
    return url


# ---------------------------------------------------------------------------
# Server-side upload (used by CSV imports and /files/upload endpoint)
# ---------------------------------------------------------------------------


async def upload_file(
    db: AsyncSession,
    file: UploadFile,
    uploaded_by_user_id: uuid.UUID,
) -> FileAsset:
    """Read the uploaded file, store to S3, and create a FileAsset row.

    Raises HTTPException(500) if the S3 upload fails — never falls back to
    local disk.
    """
    from app.exceptions import ValidationError

    content = await file.read()
    size = len(content)
    if size > MAX_FILE_SIZE:
        raise ValidationError(f"File exceeds maximum size of {MAX_FILE_SIZE // (1024*1024)} MB")

    mime_type = file.content_type or "application/octet-stream"
    if mime_type not in ALLOWED_MIME_TYPES:
        raise ValidationError(f"MIME type '{mime_type}' is not allowed")
    checksum = hashlib.sha256(content).hexdigest()

    backend = get_storage_backend()
    object_key = new_object_key(file.filename or "file")

    try:
        await backend.upload(object_key, content, mime_type)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="File upload failed: could not write to storage",
        ) from exc

    asset = FileAsset(
        uploaded_by_user_id=uploaded_by_user_id,
        storage_provider=backend.provider_name,
        bucket_name=backend.bucket,
        object_key=object_key,
        original_filename=file.filename or "unknown",
        mime_type=mime_type,
        size_bytes=size,
        checksum_sha256=checksum,
        upload_status=FileUploadStatus.UPLOADED,
        scan_status=FileScanStatus.PENDING,
        created_at=datetime.now(UTC),
    )
    db.add(asset)
    await db.flush()

    from app.services.outbox import OutboxPublisher

    await OutboxPublisher.publish(
        db=db,
        event_type="file.uploaded",
        payload={"asset_id": str(asset.id), "object_key": asset.object_key},
        entity_id=str(asset.id),
        aggregate_type="file_asset",
        idempotency_key=f"file.uploaded:{asset.id}",
    )

    await db.commit()
    await db.refresh(asset)
    return asset
