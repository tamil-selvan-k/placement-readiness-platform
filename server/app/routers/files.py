"""File asset endpoints: presign, confirm, list, get, delete, local-upload."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from fastapi import APIRouter, BackgroundTasks, Depends, Request, UploadFile

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user
from app.models.enums import FileScanStatus, FileUploadStatus
from app.models.file import FileAsset
from app.models.identity import StudentProfile
from app.schemas.files import (
    AttachmentResponse,
    ConfirmResponse,
    FileUploadResponse,
    PresignRequest,
    PresignResponse,
)
from app.services.files import (
    MAX_FILE_SIZE,
    confirm_upload,
    create_presign,
    get_download_url,
    upload_file,
)

router = APIRouter(prefix="/files", tags=["files"])
logger = logging.getLogger(__name__)

# MIME types / extensions that indicate a resume / CV document
_RESUME_MIME_TYPES: frozenset[str] = frozenset(
    {
        "application/pdf",
        "text/plain",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
)
_RESUME_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".txt", ".doc", ".docx", ".cv", ".resume"}
)


def _is_text_extractable(mime_type: str) -> bool:
    """Return True only for MIME types _decode_for_extraction can actually decode.

    Avoids downloading binary files (PDF, DOCX) from S3 when we have no parser for them.
    """
    return mime_type == "text/plain" or mime_type.startswith("text/")


def _looks_like_resume(filename: str, mime_type: str) -> bool:
    if mime_type in _RESUME_MIME_TYPES:
        return True
    lower = filename.lower()
    return any(lower.endswith(ext) for ext in _RESUME_EXTENSIONS)


def _decode_for_extraction(mime_type: str, raw: bytes) -> str | None:
    """Decode raw bytes to plain text for resume extraction.

    Returns None for binary formats (PDF, DOCX, DOC) that require a dedicated
    parser — passing their binary data through UTF-8/latin-1 produces garbled
    content and wastes LLM budget.  Add pypdf / python-docx support here when
    proper parsing is needed.
    """
    if mime_type == "text/plain" or mime_type.startswith("text/"):
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin-1", errors="replace")
    logger.debug(
        "Resume extraction skipped for binary MIME type %r — "
        "add a parser (pypdf, python-docx) to handle this format",
        mime_type,
    )
    return None


# ---------------------------------------------------------------------------
# Presigned-upload flow
# ---------------------------------------------------------------------------


@router.post("/presign", response_model=PresignResponse, status_code=201)
async def presign(
    body: PresignRequest,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a FileAsset (PENDING) and return a presigned PUT URL."""
    asset, upload_url = await create_presign(
        db,
        filename=body.filename,
        mime_type=body.mime_type,
        uploaded_by_user_id=current_user.id,
        size_bytes=body.size_bytes,
    )
    return PresignResponse(
        asset_id=asset.id,
        upload_url=upload_url,
        upload_method="PUT",
        expires_at=asset.presign_expires_at,
    )


@router.put("/{asset_id}/content", status_code=204)
async def upload_local_content(
    asset_id: str,
    request: Request,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Accept raw bytes for local-backend presigned uploads (dev only).

    After calling this, POST /files/{asset_id}/confirm to mark it UPLOADED.
    """
    from app.exceptions import ForbiddenError, NotFoundError, ValidationError
    from app.services.storage import LocalStorageBackend, get_storage_backend

    backend = get_storage_backend()
    if not isinstance(backend, LocalStorageBackend):
        raise ForbiddenError("Direct content upload is only available in local mode")

    # Read the full body and validate size BEFORE acquiring the row lock so the
    # lock is not held across the entire client upload network transfer.
    body = await request.body()
    if len(body) > MAX_FILE_SIZE:
        raise ValidationError(
            f"File exceeds maximum size of {MAX_FILE_SIZE // (1024 * 1024)} MB"
        )

    # SELECT FOR UPDATE: prevents a concurrent POST /confirm from transitioning
    # the asset to UPLOADED between our status check and the byte write.
    result = await db.execute(
        sa.select(FileAsset)
        .where(
            FileAsset.id == asset_id,
            FileAsset.deleted_at.is_(None),
        )
        .with_for_update()
    )
    asset = result.scalar_one_or_none()
    if asset is None:
        raise NotFoundError("File asset not found")
    if str(asset.uploaded_by_user_id) != str(current_user.id):
        raise ForbiddenError("Not your file")

    # Reject if the presign has expired — mirrors the check in confirm_upload.
    if asset.presign_expires_at is not None and datetime.now(UTC) > asset.presign_expires_at:
        raise ValidationError(
            f"Presign for asset {asset_id} expired at "
            f"{asset.presign_expires_at.isoformat()}"
        )

    # Reject non-PENDING assets — prevents silent overwrite of confirmed bytes.
    if asset.upload_status != FileUploadStatus.PENDING:
        raise ForbiddenError("Asset is no longer PENDING — content cannot be replaced")

    # Offload synchronous disk write to a thread so the event loop is not blocked
    # for large files (up to 50 MB).
    await asyncio.to_thread(backend.write_local, asset.object_key, body)

    asset.size_bytes = len(body)
    await db.commit()


@router.post("/{asset_id}/confirm", response_model=ConfirmResponse)
async def confirm(
    asset_id: str,
    background_tasks: BackgroundTasks,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Confirm that a presigned upload completed (PENDING → UPLOADED).

    Row-level lock prevents duplicate confirmations racing on PENDING.
    Resume extraction is queued for text resumes; binary formats (PDF, DOCX)
    require a dedicated parser and are skipped until one is added.
    """
    from app.exceptions import ForbiddenError, NotFoundError

    result = await db.execute(
        sa.select(FileAsset)
        .where(
            FileAsset.id == asset_id,
            FileAsset.deleted_at.is_(None),
        )
        .with_for_update()
    )
    asset = result.scalar_one_or_none()
    if asset is None:
        raise NotFoundError("File asset not found")
    if str(asset.uploaded_by_user_id) != str(current_user.id):
        raise ForbiddenError("Not your file")

    asset = await confirm_upload(db, asset)

    # Only download for text types — PDF/DOCX have no parser yet, so fetching
    # up to 50 MB only to discard it wastes S3 bandwidth on every confirm.
    if _looks_like_resume(asset.original_filename, asset.mime_type) and _is_text_extractable(asset.mime_type):
        from app.services.storage import get_storage_backend

        backend = get_storage_backend()
        sp_result = await db.execute(
            sa.select(StudentProfile).where(StudentProfile.user_id == current_user.id)
        )
        student_profile = sp_result.scalar_one_or_none()
        if student_profile is not None:
            # Wrap download + extraction in try/except: confirm_upload has already
            # committed UPLOADED, so a download failure must not return 500 — the
            # client has no way to retry confirm and would be permanently stuck.
            try:
                raw = await backend.download(asset.object_key)
                file_text = _decode_for_extraction(asset.mime_type, raw)
                if file_text is not None:
                    from app.services.resume import extract_resume

                    background_tasks.add_task(
                        extract_resume, db, student_profile.id, file_text
                    )
            except Exception:
                logger.exception(
                    "Resume extraction skipped — download failed for asset_id=%s "
                    "(asset is UPLOADED; client can proceed normally)",
                    asset_id,
                )

    return asset


# ---------------------------------------------------------------------------
# CRUD — list, get, delete
# ---------------------------------------------------------------------------


@router.get("", response_model=list[AttachmentResponse])
async def list_attachments(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List all non-deleted file assets uploaded by the current user."""
    result = await db.execute(
        sa.select(FileAsset)
        .where(
            FileAsset.uploaded_by_user_id == current_user.id,
            FileAsset.deleted_at.is_(None),
        )
        .order_by(FileAsset.created_at.desc())
    )
    assets = result.scalars().all()
    out = []
    for a in assets:
        out.append(
            AttachmentResponse(
                id=a.id,
                original_filename=a.original_filename,
                mime_type=a.mime_type,
                size_bytes=a.size_bytes,
                upload_status=a.upload_status,
                scan_status=a.scan_status,
                download_url=await get_download_url(a),
                created_at=a.created_at,
                deleted_at=a.deleted_at,
            )
        )
    return out


@router.get("/{asset_id}/local-download")
async def download_local(
    asset_id: str,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Serve a file stored in local mode (dev only) with ownership check.

    Returns the raw bytes with the asset's original content-type.
    This is the endpoint LocalStorageBackend.presign_get points to.
    """
    from fastapi.responses import Response

    from app.exceptions import ForbiddenError, NotFoundError
    from app.services.storage import LocalStorageBackend, get_storage_backend

    backend = get_storage_backend()
    if not isinstance(backend, LocalStorageBackend):
        raise ForbiddenError("Not in local mode")

    result = await db.execute(
        sa.select(FileAsset).where(
            FileAsset.id == asset_id,
            FileAsset.deleted_at.is_(None),
        )
    )
    asset = result.scalar_one_or_none()
    if asset is None:
        raise NotFoundError("File asset not found")
    if str(asset.uploaded_by_user_id) != str(current_user.id):
        raise ForbiddenError("Not your file")

    # Only serve bytes for assets that have completed the confirm lifecycle.
    if asset.upload_status not in (
        FileUploadStatus.UPLOADED,
        FileUploadStatus.PROCESSING,
        FileUploadStatus.PROCESSED,
    ):
        raise NotFoundError("File is not yet available for download")

    # Never serve quarantined content.
    if asset.scan_status == FileScanStatus.QUARANTINED:
        raise ForbiddenError("File has been quarantined and cannot be downloaded")

    # Offload synchronous disk read to a thread to avoid blocking the event loop.
    data = await asyncio.to_thread(backend.read_local, asset.object_key)
    if data is None:
        raise NotFoundError("File not found in local storage")
    return Response(content=data, media_type=asset.mime_type)


@router.get("/{asset_id}", response_model=AttachmentResponse)
async def get_attachment(
    asset_id: str,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get a single attachment (with a fresh download URL)."""
    from app.exceptions import ForbiddenError, NotFoundError

    result = await db.execute(
        sa.select(FileAsset).where(
            FileAsset.id == asset_id,
            FileAsset.deleted_at.is_(None),
        )
    )
    asset = result.scalar_one_or_none()
    if asset is None:
        raise NotFoundError("File asset not found")
    if str(asset.uploaded_by_user_id) != str(current_user.id):
        raise ForbiddenError("Not your file")

    return AttachmentResponse(
        id=asset.id,
        original_filename=asset.original_filename,
        mime_type=asset.mime_type,
        size_bytes=asset.size_bytes,
        upload_status=asset.upload_status,
        scan_status=asset.scan_status,
        download_url=await get_download_url(asset),
        created_at=asset.created_at,
        deleted_at=asset.deleted_at,
    )


@router.delete("/{asset_id}", status_code=204)
async def delete_attachment(
    asset_id: str,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Soft-delete a file asset and remove it from storage."""
    from app.exceptions import ForbiddenError, NotFoundError

    result = await db.execute(
        sa.select(FileAsset).where(
            FileAsset.id == asset_id,
            FileAsset.deleted_at.is_(None),
        )
    )
    asset = result.scalar_one_or_none()
    if asset is None:
        raise NotFoundError("File asset not found")
    if str(asset.uploaded_by_user_id) != str(current_user.id):
        raise ForbiddenError("Not your file")

    # Soft-delete the DB row first so the asset is immediately invisible to the
    # user regardless of whether storage cleanup succeeds.
    asset.deleted_at = datetime.now(UTC)
    await db.commit()

    # Always attempt storage delete — including PENDING assets that may have had
    # bytes written via PUT /files/{id}/content before confirm was called.
    from app.services.storage import get_storage_backend

    backend = get_storage_backend()
    try:
        await backend.delete(asset.object_key)
    except Exception:
        # DB row is already committed as deleted — file is gone from the user's
        # view.  Log the orphan; S3 lifecycle rules or a periodic sweep will
        # clean it up.  Return 204 so the client isn't confused by a 500 for
        # work that is already complete on the DB side.
        logger.exception(
            "Storage delete failed for object_key=%r asset_id=%s — "
            "row is soft-deleted; orphan must be purged separately",
            asset.object_key,
            asset_id,
        )


# ---------------------------------------------------------------------------
# Legacy multipart upload (kept for backward-compat and CSV import path)
# ---------------------------------------------------------------------------


@router.post("/upload", response_model=FileUploadResponse, status_code=201)
async def upload(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Upload a file via multipart form-data (legacy / server-side use only)."""
    file_bytes = await file.read()
    await file.seek(0)

    asset = await upload_file(db, file, current_user.id)

    filename = file.filename or ""
    mime_type = file.content_type or "application/octet-stream"

    if _looks_like_resume(filename, mime_type):
        sp_result = await db.execute(
            sa.select(StudentProfile).where(StudentProfile.user_id == current_user.id)
        )
        student_profile = sp_result.scalar_one_or_none()
        if student_profile is not None:
            file_text = _decode_for_extraction(mime_type, file_bytes)
            if file_text is not None:
                from app.services.resume import extract_resume

                background_tasks.add_task(
                    extract_resume,
                    db,
                    student_profile.id,
                    file_text,
                )

    return asset
