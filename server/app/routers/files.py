"""File asset endpoints: presign, confirm, list, get, delete, upload."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from fastapi import APIRouter, BackgroundTasks, Depends, Query, UploadFile

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user
from app.models.file import FileAsset
from app.models.identity import StudentProfile
from app.schemas.files import (
    AttachmentResponse,
    ConfirmResponse,
    FileUploadResponse,
    PaginatedAttachmentsResponse,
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


async def _background_extract_resume_from_key(
    student_profile_id: uuid.UUID,
    object_key: str,
) -> None:
    """Download PDF from storage and extract resume data as a background task.

    Creates its own DB session so the response is not blocked by the S3
    download, and so the session lifetime is not tied to the HTTP request.
    Never raises — all failures are logged.
    """
    from app.database import async_session_factory
    from app.services.resume import extract_resume
    from app.services.storage import get_storage_backend

    try:
        backend = get_storage_backend()
        pdf_bytes = await backend.download(object_key)
        async with async_session_factory() as db:
            await extract_resume(db, student_profile_id, pdf_bytes)
    except Exception:
        logger.exception(
            "Background resume extraction failed for student_profile_id=%s object_key=%s",
            student_profile_id,
            object_key,
        )


# Only PDF resumes are accepted — deterministic parser requires PDF bytes.
_RESUME_MIME_TYPES: frozenset[str] = frozenset({"application/pdf"})
_RESUME_EXTENSIONS: frozenset[str] = frozenset({".pdf"})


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

    if _looks_like_resume(asset.original_filename, asset.mime_type):
        sp_result = await db.execute(
            sa.select(StudentProfile).where(StudentProfile.user_id == current_user.id)
        )
        student_profile = sp_result.scalar_one_or_none()
        if student_profile is not None:
            student_profile.resume_file_asset_id = asset.id
            await db.commit()
            # Queue download + extraction as a background task so the confirm
            # response is not blocked waiting for an S3 round-trip.  The helper
            # creates its own DB session and never raises.
            background_tasks.add_task(
                _background_extract_resume_from_key,
                student_profile.id,
                asset.object_key,
            )

    return asset


# ---------------------------------------------------------------------------
# CRUD — list, get, delete
# ---------------------------------------------------------------------------


@router.get("", response_model=PaginatedAttachmentsResponse)
async def list_attachments(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List non-deleted file assets uploaded by the current user (paginated)."""
    base_where = (
        FileAsset.uploaded_by_user_id == current_user.id,
        FileAsset.deleted_at.is_(None),
    )

    count_result = await db.execute(
        sa.select(sa.func.count()).select_from(FileAsset).where(*base_where)
    )
    total: int = count_result.scalar_one()

    result = await db.execute(
        sa.select(FileAsset)
        .where(*base_where)
        .order_by(FileAsset.created_at.desc())
        .offset(offset)
        .limit(limit)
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
    return PaginatedAttachmentsResponse(items=out, total=total, limit=limit, offset=offset)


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
    """Atomically delete a file asset from both storage and the DB.

    Order:
    1. Delete from S3 — delete_object is always idempotent (returns 204 even
       for non-existent keys). Any real S3 error propagates as 500 and aborts
       before the DB is touched.
    2. Commit all DB changes together:
       - Soft-delete the asset row.
       - Nullify student_profile.resume_file_asset_id if it referenced this asset,
         preventing a dangling FK pointer to a deleted file.
       - Mark any pending outbox scan events for this asset as processed so the
         scan worker does not retry downloading an object that no longer exists.
    """
    from app.exceptions import ForbiddenError, NotFoundError
    from app.models.audit import OutboxEvent
    from app.services.storage import get_storage_backend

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

    # 1. S3 delete first — any real failure (auth, network) raises and aborts.
    backend = get_storage_backend()
    await backend.delete(asset.object_key)

    # 2. All DB mutations in a single commit.
    now = datetime.now(UTC)

    asset.deleted_at = now

    # Nullify resume pointer if this file was the student's active resume.
    sp_result = await db.execute(
        sa.select(StudentProfile).where(
            StudentProfile.resume_file_asset_id == asset.id
        )
    )
    profile = sp_result.scalar_one_or_none()
    if profile is not None:
        profile.resume_file_asset_id = None
        logger.info(
            "delete_attachment: cleared resume_file_asset_id on student_profile for asset_id=%s",
            asset_id,
        )

    # Prevent the scan worker from retrying a file that no longer exists in S3.
    await db.execute(
        sa.update(OutboxEvent)
        .where(
            OutboxEvent.aggregate_type == "file_asset",
            OutboxEvent.aggregate_id == asset.id,
            OutboxEvent.scan_processed_at.is_(None),
        )
        .values(scan_processed_at=now)
    )

    await db.commit()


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
    from app.exceptions import ValidationError

    # Bounded read: reject oversized files before consuming memory.
    # Read one byte over the limit so we can distinguish "exactly at limit"
    # from "over limit" without reading unboundedly into memory.
    file_bytes = await file.read(MAX_FILE_SIZE + 1)
    if len(file_bytes) > MAX_FILE_SIZE:
        raise ValidationError(
            f"File exceeds maximum size of {MAX_FILE_SIZE // (1024 * 1024)} MB"
        )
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
            student_profile.resume_file_asset_id = asset.id
            await db.commit()
            from app.services.resume import extract_resume

            background_tasks.add_task(
                extract_resume,
                db,
                student_profile.id,
                file_bytes,
            )

    return asset
