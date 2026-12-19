"""File asset model."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import FileScanStatus, FileUploadStatus


class FileAsset(Base):
    __tablename__ = "file_asset"
    __table_args__ = (
        UniqueConstraint("bucket_name", "object_key", name="uq_file_asset_bucket_key"),
        Index("ix_file_asset_checksum_sha256", "checksum_sha256"),
        Index("ix_file_asset_uploaded_by_user_id", "uploaded_by_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    storage_provider: Mapped[str] = mapped_column(String(60), nullable=False)
    bucket_name: Mapped[str] = mapped_column(String(180), nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(160), nullable=False)
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, default=0)
    checksum_sha256: Mapped[str | None] = mapped_column(sa.CHAR(64), nullable=True)
    scan_status: Mapped[FileScanStatus] = mapped_column(
        sa.Enum(
            FileScanStatus, name="file_scan_status", create_constraint=False, native_enum=False
        ),
        nullable=False,
        server_default=text("'PENDING'"),
    )
    upload_status: Mapped[FileUploadStatus] = mapped_column(
        sa.Enum(
            FileUploadStatus,
            name="file_upload_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
        server_default=text("'UPLOADED'"),
    )
    presign_expires_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
