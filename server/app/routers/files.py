"""File asset endpoints: presign, confirm, list, get, delete, upload."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from fastapi import APIRouter, BackgroundTasks, Depends, Query, UploadFile

if TYPE_CHECKING:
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
    confirm_upload,
    create_presign,
    get_download_url,
    upload_file,
)

router = APIRouter(prefix="/files", tags=["files"])
logger = logging.getLogger(__name__)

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
                pdf_bytes = await backend.download(asset.object_key)
                from app.services.resume import extract_resume

                background_tasks.add_task(
                    extract_resume, db, student_profile.id, pdf_bytes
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

    # Always attempt storage delete — this cleans up S3 objects for both
    # PENDING and confirmed assets.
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
            from app.services.resume import extract_resume

            background_tasks.add_task(
                extract_resume,
                db,
                student_profile.id,
                file_bytes,
            )

    return asset
