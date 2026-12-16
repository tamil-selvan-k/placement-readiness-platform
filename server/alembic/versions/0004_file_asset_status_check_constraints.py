"""Add CHECK constraints on file_asset.upload_status and scan_status.

Both columns are stored as VARCHAR (native_enum=False). Without a constraint
the database accepted any string; these constraints enforce the allowed enum
values at the DB level so invalid writes are rejected before reaching the ORM.

NOT VALID is intentionally NOT used here — the table is new (added in 0001)
and contains no rows in any environment that has run previous migrations
without the file attachment feature enabled, so full validation on creation
is safe and preferable.
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_file_asset_upload_status",
        "file_asset",
        "upload_status IN ('PENDING','UPLOADED','PROCESSING','PROCESSED','FAILED')",
    )
    op.create_check_constraint(
        "ck_file_asset_scan_status",
        "file_asset",
        "scan_status IN ('PENDING','CLEAN','QUARANTINED','FAILED')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_file_asset_scan_status", "file_asset")
    op.drop_constraint("ck_file_asset_upload_status", "file_asset")
