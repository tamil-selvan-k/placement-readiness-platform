"""Add scan_processed_at to outbox_event and pending scan index.

Adds a worker-owned tracking column ``scan_processed_at`` to ``outbox_event``
so the AV scan worker can poll for unprocessed events using the transactional
outbox pattern (no Redis pub/sub dependency).

Also adds ``ix_outbox_scan_pending`` for efficient poll queries filtered by
``event_type``, ``scan_processed_at``, and ``next_attempt_at``.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add scan_processed_at column — NULL means not yet scanned, non-NULL means done.
    op.execute(
        "ALTER TABLE outbox_event "
        "ADD COLUMN IF NOT EXISTS scan_processed_at TIMESTAMP WITH TIME ZONE NULL"
    )

    # Covering index for the scan worker poll query:
    # WHERE event_type = 'file.uploaded' AND scan_processed_at IS NULL
    # AND (next_attempt_at IS NULL OR next_attempt_at <= now)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_outbox_scan_pending "
        "ON outbox_event (event_type, scan_processed_at, next_attempt_at)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_outbox_scan_pending")
    op.execute("ALTER TABLE outbox_event DROP COLUMN IF EXISTS scan_processed_at")
