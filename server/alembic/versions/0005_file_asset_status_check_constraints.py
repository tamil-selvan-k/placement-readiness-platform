"""Add CHECK constraints on file_asset.upload_status and scan_status.

Both columns are stored as VARCHAR (native_enum=False). Without a constraint
the database accepted any string; these constraints enforce the allowed enum
values at the DB level so invalid writes are rejected before reaching the ORM.

Migration 0004 adds the upload_status column with server_default 'UPLOADED',
so all existing rows satisfy the CHECK before this migration runs.  Full
validation (no NOT VALID) is therefore safe.
"""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # IF NOT EXISTS guards: 0001's create_all uses create_constraint=False on these
    # enum columns, so constraints are not created there — but guard anyway for safety.
    op.execute(sa.text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'ck_file_asset_upload_status'
            ) THEN
                ALTER TABLE file_asset ADD CONSTRAINT ck_file_asset_upload_status
                    CHECK (upload_status IN ('PENDING','UPLOADED','PROCESSING','PROCESSED','FAILED'));
            END IF;
        END $$
    """))
    op.execute(sa.text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'ck_file_asset_scan_status'
            ) THEN
                ALTER TABLE file_asset ADD CONSTRAINT ck_file_asset_scan_status
                    CHECK (scan_status IN ('PENDING','CLEAN','QUARANTINED','FAILED'));
            END IF;
        END $$
    """))


def downgrade() -> None:
    op.drop_constraint("ck_file_asset_scan_status", "file_asset", type_="check")
    op.drop_constraint("ck_file_asset_upload_status", "file_asset", type_="check")
