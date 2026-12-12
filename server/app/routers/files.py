"""File upload endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user
from app.schemas.files import FileUploadResponse
from app.services.files import upload_file

router = APIRouter(prefix="/files", tags=["files"])


@router.post("/upload", response_model=FileUploadResponse, status_code=201)
async def upload(
    file: UploadFile,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Upload a file. Returns the file asset metadata."""
    asset = await upload_file(db, file, current_user.id)
    return asset
