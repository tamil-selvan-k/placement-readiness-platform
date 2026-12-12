"""Pydantic schemas for file asset endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class FileUploadResponse(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    scan_status: str
    created_at: datetime

    model_config = {"from_attributes": True}
