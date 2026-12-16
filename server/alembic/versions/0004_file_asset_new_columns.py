"""Add upload_status, presign_expires_at, and deleted_at to file_asset.

Migration 0001 uses Base.metadata.create_all() which snapshot-creates the
schema from the ORM models at the time it first runs.  These three columns
were added to FileAsset after some databases had already run 0001, so they
must be added explicitly here.

ADD COLUMN IF NOT EXISTS is used because on a *fresh* install 0001 will have
already created the columns from the current model — in that case this
migration is a safe no-op.  On an existing database (which ran 0001 before
the columns were added) the ALTER TABLE actually executes.
"""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # IF NOT EXISTS: idempotent for fresh installs where 0001's create_all()
    # already created these columns from the current model.
    op.execute(sa.text(
        "ALTER TABLE file_asset "
        "ADD COLUMN IF NOT EXISTS upload_status VARCHAR(50) NOT NULL DEFAULT 'UPLOADED'"
    ))
    op.execute(sa.text(
        "ALTER TABLE file_asset "
        "ADD COLUMN IF NOT EXISTS presign_expires_at TIMESTAMP WITH TIME ZONE"
    ))
    op.execute(sa.text(
        "ALTER TABLE file_asset "
        "ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITH TIME ZONE"
    ))


def downgrade() -> None:
    op.drop_column("file_asset", "deleted_at")
    op.drop_column("file_asset", "presign_expires_at")
    op.drop_column("file_asset", "upload_status")
