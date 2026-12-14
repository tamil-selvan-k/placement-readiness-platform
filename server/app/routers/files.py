"""File upload endpoints."""

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user
from app.models.identity import StudentProfile
from app.schemas.files import FileUploadResponse
from app.services.files import upload_file

router = APIRouter(prefix="/files", tags=["files"])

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
    """Return True if the file is likely a resume based on MIME type or extension."""
    if mime_type in _RESUME_MIME_TYPES:
        return True
    lower = filename.lower()
    return any(lower.endswith(ext) for ext in _RESUME_EXTENSIONS)


@router.post("/upload", response_model=FileUploadResponse, status_code=201)
async def upload(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Upload a file. Returns the file asset metadata.

    If the file looks like a resume, triggers resume extraction as a background task.
    """
    # Read file bytes BEFORE upload_file consumes the UploadFile stream.
    file_bytes = await file.read()
    await file.seek(0)  # Reset pointer so upload_file can re-read the content.

    asset = await upload_file(db, file, current_user.id)

    filename = file.filename or ""
    mime_type = file.content_type or "application/octet-stream"

    if _looks_like_resume(filename, mime_type):
        sp_result = await db.execute(
            select(StudentProfile).where(StudentProfile.user_id == current_user.id)
        )
        student_profile = sp_result.scalar_one_or_none()
        if student_profile is not None:
            from app.services.resume import extract_resume

            # Decode raw bytes to text. UTF-8 for plain-text resumes; fall back to
            # latin-1 (with replacement) for binary formats (PDF, Word) so the LLM
            # receives the raw character stream rather than just the filename.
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
