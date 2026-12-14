"""Phase 10: agent_type/messages_history/parent_llm_run_id on llm_run; agent_tool_call table.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_run", sa.Column("parent_llm_run_id", sa.Uuid(), nullable=True))
    op.add_column("llm_run", sa.Column("agent_type", sa.String(80), nullable=True))
    op.add_column("llm_run", sa.Column("messages_history", JSONB(), nullable=True))
    op.create_foreign_key(
        "fk_llm_run_parent_run",
        "llm_run",
        "llm_run",
        ["parent_llm_run_id"],
        ["id"],
    )

    op.create_table(
        "agent_tool_call",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "llm_run_id",
            sa.Uuid(),
            sa.ForeignKey("llm_run.id"),
            nullable=False,
        ),
        sa.Column("turn_number", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(120), nullable=False),
        sa.Column("input_json", JSONB(), nullable=True),
        sa.Column("output_json", JSONB(), nullable=True),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default="RUNNING"
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_agent_tool_call_run_turn",
        "agent_tool_call",
        ["llm_run_id", "turn_number"],
    )


def downgrade() -> None:
    op.drop_index("ix_agent_tool_call_run_turn", table_name="agent_tool_call")
    op.drop_table("agent_tool_call")
    op.drop_constraint("fk_llm_run_parent_run", "llm_run", type_="foreignkey")
    op.drop_column("llm_run", "messages_history")
    op.drop_column("llm_run", "agent_type")
    op.drop_column("llm_run", "parent_llm_run_id")
