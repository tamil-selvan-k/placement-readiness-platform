"""Make evaluation_result.evaluation_rubric_id nullable.

Allows evaluation rows to be created with INSUFFICIENT_EVIDENCE status
when no rubric is configured for an interview.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("evaluation_result", "evaluation_rubric_id", nullable=True)


def downgrade() -> None:
    # Remove rows that would violate NOT NULL before reinstating the constraint
    op.execute(
        "DELETE FROM evaluation_result WHERE evaluation_rubric_id IS NULL"
    )
    op.alter_column("evaluation_result", "evaluation_rubric_id", nullable=False)
