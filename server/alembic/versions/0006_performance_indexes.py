"""Add covering indexes for common dashboard query patterns.

These indexes target the most expensive queries identified in Phase 15 audit:

1. ``interview_attempt(institution_id, created_at DESC)``
   — trainer/super-admin dashboard: "latest N attempts for institution"

2. ``interview_attempt(institution_id, attempt_status)``
   — dashboard status breakdown: count by status per institution

3. ``audit_log(institution_id, occurred_at DESC)``
   — audit trail: "recent events for institution" (index already exists via
     ix_audit_log_institution_occurred; this migration is a no-op for it and
     only adds the attempt indexes)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. interview_attempt — institution + time-ordered access
    op.create_index(
        "ix_interview_attempt_institution_created",
        "interview_attempt",
        ["institution_id", "created_at"],
        postgresql_ops={"created_at": "DESC NULLS LAST"},
    )

    # 2. interview_attempt — institution + status (dashboard status breakdown)
    op.create_index(
        "ix_interview_attempt_institution_status",
        "interview_attempt",
        ["institution_id", "attempt_status"],
    )

    # 3. audit_log — institution + time-ordered access
    #    (ix_audit_log_institution_occurred already created by the ORM in 0001;
    #     guard with IF NOT EXISTS via raw SQL to stay idempotent)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_audit_log_institution_occurred_desc "
        "ON audit_log (institution_id, occurred_at DESC NULLS LAST)"
    )


def downgrade() -> None:
    op.execute(
        "DROP INDEX IF EXISTS ix_audit_log_institution_occurred_desc"
    )
    op.drop_index(
        "ix_interview_attempt_institution_status",
        table_name="interview_attempt",
    )
    op.drop_index(
        "ix_interview_attempt_institution_created",
        table_name="interview_attempt",
    )
