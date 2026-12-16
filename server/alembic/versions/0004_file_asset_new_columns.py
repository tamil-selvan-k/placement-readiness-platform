"""Add upload_status, presign_expires_at, and deleted_at to file_asset.

Migration 0001 used Base.metadata.create_all(), which snapshot-created the
schema from the ORM models at that point in time.  These three columns were
added to the FileAsset model after 0001 ran, so they must be added explicitly
here for databases that were created before the file attachment feature.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import TIMESTAMP

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "file_asset",
        sa.Column(
            "upload_status",
            sa.String(length=50),
            nullable=False,
            server_default="UPLOADED",
        ),
    )
    op.add_column(
        "file_asset",
        sa.Column("presign_expires_at", TIMESTAMP(timezone=True), nullable=True),
    )
    op.add_column(
        "file_asset",
        sa.Column("deleted_at", TIMESTAMP(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("file_asset", "deleted_at")
    op.drop_column("file_asset", "presign_expires_at")
    op.drop_column("file_asset", "upload_status")
