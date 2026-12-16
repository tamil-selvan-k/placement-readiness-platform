"""File asset endpoints: presign, confirm, list, get, delete, local-upload."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from fastapi import APIRouter, BackgroundTasks, Depends, Request, UploadFile

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user
from app.models.enums import FileUploadStatus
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


def _looks_like_resume(filename: str, mime_type: str) -> bool:
    if mime_type in _RESUME_MIME_TYPES:
        return True
    lower = filename.lower()
    return any(lower.endswith(ext) for ext in _RESUME_EXTENSIONS)


# ---------------------------------------------------------------------------
# Presigned-upload flow
# ---------------------------------------------------------------------------


@router.post("/presign", response_model=PresignResponse, status_code=201)
async def presign(
    body: PresignRequest,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a FileAsset (PENDING) and return a presigned PUT URL.

    The client must PUT the raw file bytes to ``upload_url`` before calling
    ``POST /files/{asset_id}/confirm``.
    For the local backend ``upload_method`` is ``PUT`` and the URL points
    at this server's own ``PUT /files/{asset_id}/content`` endpoint.
    For S3 ``upload_method`` is ``PUT`` and the URL is an S3 presigned URL.
    """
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
    """Accept raw bytes for local-backend presigned uploads.

    This endpoint replaces the S3 presigned PUT URL in local/dev mode.
    After calling this, POST /files/{asset_id}/confirm to mark it UPLOADED.
    """
    from app.exceptions import ForbiddenError, NotFoundError
    from app.services.storage import LocalStorageBackend, get_storage_backend

    backend = get_storage_backend()
    if not isinstance(backend, LocalStorageBackend):
        raise ForbiddenError("Direct content upload is only available in local mode")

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

    body = await request.body()
    backend.write_local(asset.object_key, body)

    # Persist the actual file size now that we have the bytes.
    asset.size_bytes = len(body)
    await db.commit()


@router.post("/{asset_id}/confirm", response_model=ConfirmResponse)
async def confirm(
    asset_id: str,
    background_tasks: BackgroundTasks,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Confirm that a presigned upload completed.

    Transitions the asset from PENDING → UPLOADED and queues resume
    extraction if the file looks like a CV/resume.
    """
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

    asset = await confirm_upload(db, asset)

    if _looks_like_resume(asset.original_filename, asset.mime_type):
        from app.services.storage import LocalStorageBackend, get_storage_backend

        backend = get_storage_backend()
        sp_result = await db.execute(
            sa.select(StudentProfile).where(StudentProfile.user_id == current_user.id)
        )
        student_profile = sp_result.scalar_one_or_none()
        if student_profile is not None and isinstance(backend, LocalStorageBackend):
            raw = backend.read_local(asset.object_key) or b""
            try:
                file_text = raw.decode("utf-8")
            except UnicodeDecodeError:
                file_text = raw.decode("latin-1", errors="replace")

            from app.services.resume import extract_resume

            background_tasks.add_task(extract_resume, db, student_profile.id, file_text)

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
    from datetime import UTC, datetime

    from app.exceptions import ForbiddenError, NotFoundError
    from app.services.storage import get_storage_backend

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

    # Soft-delete the DB row first. If the storage delete then fails we have an
    # orphan object in S3 (recoverable), not a ghost row that looks still-live.
    asset.deleted_at = datetime.now(UTC)
    await db.commit()

    if asset.upload_status != FileUploadStatus.PENDING:
        backend = get_storage_backend()
        try:
            await backend.delete(asset.object_key)
        except Exception:
            # DB row is already committed as deleted — the file is gone from the
            # user's view.  Log the orphan for async cleanup (S3 lifecycle rules
            # or a periodic sweep) and return 204 rather than confusing the
            # client with a 500 for work that is already complete on the DB side.
            logger.exception(
                "Storage delete failed for object_key=%r asset_id=%s — "
                "row is soft-deleted; orphan must be purged separately",
                asset.object_key,
                asset_id,
            )


# ---------------------------------------------------------------------------
# Local-backend raw content GET (dev only)
# ---------------------------------------------------------------------------


@router.get("/local-content/{safe_key}")
async def get_local_content(
    safe_key: str,
    current_user: Any = Depends(require_active_user),
) -> Any:
    """Serve a file stored in local mode (dev only).

    Returns the raw bytes with the original content-type.
    """
    from fastapi.responses import Response

    from app.exceptions import ForbiddenError, NotFoundError
    from app.services.storage import LocalStorageBackend, get_storage_backend

    backend = get_storage_backend()
    if not isinstance(backend, LocalStorageBackend):
        raise ForbiddenError("Not in local mode")

    # Reconstruct the object_key from the safe_key (reverse of replace("/", "_"))
    # We serve without an exact ownership check here because the URL itself
    # is a capability (guessability is low due to UUID component).
    data = backend.read_local(safe_key)
    if data is None:
        raise NotFoundError("File not found")
    return Response(content=data, media_type="application/octet-stream")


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
    """Upload a file via multipart form-data (legacy / server-side use only).

    If the file looks like a resume, triggers resume extraction as a background task.
    """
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
            from app.services.resume import extract_resume

            try:
                file_text = file_bytes.decode("utf-8")
            except UnicodeDecodeError:
                file_text = file_bytes.decode("latin-1", errors="replace")

            background_tasks.add_task(
                extract_resume,
                db,
                student_profile.id,
                file_text,
            )

    return asset
