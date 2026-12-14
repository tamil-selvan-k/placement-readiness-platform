"""File asset service: upload, store metadata."""

import hashlib
import os
import uuid
from datetime import datetime, timezone

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import FileScanStatus
from app.models.file import FileAsset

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
}
# Local storage directory (would be replaced by S3 adapter in production)
UPLOAD_DIR = "/tmp/uploads"


async def upload_file(
    db: AsyncSession,
    file: UploadFile,
    uploaded_by_user_id: uuid.UUID,
) -> FileAsset:
    """Read the uploaded file, store to local disk, and create a FileAsset row."""
    from app.exceptions import ValidationError

    content = await file.read()
    size = len(content)
    if size > MAX_FILE_SIZE:
        raise ValidationError(f"File exceeds maximum size of {MAX_FILE_SIZE // (1024*1024)} MB")

    mime_type = file.content_type or "application/octet-stream"

    # Compute SHA-256 checksum
    checksum = hashlib.sha256(content).hexdigest()

    # Store the file
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    object_key = f"{uuid.uuid4()}/{file.filename or 'file'}"
    dest = os.path.join(UPLOAD_DIR, object_key.replace("/", "_"))
    with open(dest, "wb") as f:
        f.write(content)

    asset = FileAsset(
        uploaded_by_user_id=uploaded_by_user_id,
        storage_provider="local",
        bucket_name="local",
        object_key=object_key,
        original_filename=file.filename or "unknown",
        mime_type=mime_type,
        size_bytes=size,
        checksum_sha256=checksum,
        scan_status=FileScanStatus.CLEAN,
        created_at=datetime.now(timezone.utc),
    )
    db.add(asset)
    await db.flush()
    await db.commit()
    await db.refresh(asset)
    return asset
