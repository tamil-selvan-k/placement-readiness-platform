"""Pydantic schemas for file asset endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class FileUploadResponse(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    scan_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PresignRequest(BaseModel):
    filename: str = Field(..., max_length=255)
    mime_type: str = Field(..., max_length=127)
    size_bytes: int | None = Field(default=None, ge=0, le=100 * 1024 * 1024)  # max 100 MB

    @field_validator("filename")
    @classmethod
    def filename_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("filename must not be empty")
        return v.strip()


class PresignResponse(BaseModel):
    asset_id: uuid.UUID
    upload_url: str
    # HTTP method the client must use when uploading to upload_url
    upload_method: str
    expires_at: datetime | None


class ConfirmResponse(BaseModel):
    id: uuid.UUID
    upload_status: str
    original_filename: str
    mime_type: str
    size_bytes: int
    created_at: datetime

    model_config = {"from_attributes": True}


class AttachmentResponse(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    upload_status: str
    scan_status: str
    download_url: str | None
    created_at: datetime
    deleted_at: datetime | None

    model_config = {"from_attributes": True}


class PaginatedAttachmentsResponse(BaseModel):
    items: list[AttachmentResponse]
    total: int
    limit: int
    offset: int
