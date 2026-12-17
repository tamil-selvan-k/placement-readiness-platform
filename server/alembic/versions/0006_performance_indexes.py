"""Add performance indexes for dashboard query patterns.

Indexes added:
1. ``audit_log(institution_id, occurred_at DESC)`` — recent audit events per institution
   (ix_audit_log_institution_occurred already exists from 0001 ORM; this adds a
    DESC variant and is guarded with IF NOT EXISTS)
2. ``interview_attempt(attempt_status, created_at DESC)`` — fast status-ordered listing
3. ``interview_attempt(interview_configuration_id, created_at DESC)`` — config-scoped listing

Note: interview_attempt has no institution_id column; institution scope is via
interview_configuration_id → interview_configuration.institution_id.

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
    # 1. audit_log — institution + time (DESC variant; base index exists from 0001)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_audit_log_institution_occurred_desc "
        "ON audit_log (institution_id, occurred_at DESC NULLS LAST)"
    )

    # 2. interview_attempt — status + time (dashboard status/timeline queries)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_interview_attempt_status_created "
        "ON interview_attempt (attempt_status, created_at DESC NULLS LAST)"
    )

    # 3. interview_attempt — config + time (institution-scoped via config join)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_interview_attempt_config_created "
        "ON interview_attempt (interview_configuration_id, created_at DESC NULLS LAST)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_interview_attempt_config_created")
    op.execute("DROP INDEX IF EXISTS ix_interview_attempt_status_created")
    op.execute("DROP INDEX IF EXISTS ix_audit_log_institution_occurred_desc")
