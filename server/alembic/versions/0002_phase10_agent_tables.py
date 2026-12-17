"""Phase 10: agent_type/messages_history/parent_llm_run_id on llm_run; agent_tool_call table.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14
"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Use IF NOT EXISTS so this migration is safe when 0001 already added these columns
    op.execute(sa.text(
        "ALTER TABLE llm_run ADD COLUMN IF NOT EXISTS parent_llm_run_id UUID"
    ))
    op.execute(sa.text(
        "ALTER TABLE llm_run ADD COLUMN IF NOT EXISTS agent_type VARCHAR(80)"
    ))
    op.execute(sa.text(
        "ALTER TABLE llm_run ADD COLUMN IF NOT EXISTS messages_history JSONB"
    ))
    # FK may already exist — skip if so
    op.execute(sa.text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_llm_run_parent_run'
            ) THEN
                ALTER TABLE llm_run
                    ADD CONSTRAINT fk_llm_run_parent_run
                    FOREIGN KEY (parent_llm_run_id) REFERENCES llm_run(id);
            END IF;
        END $$
    """))

    # Table may already exist — skip if so
    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS agent_tool_call (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            llm_run_id UUID NOT NULL REFERENCES llm_run(id),
            turn_number INTEGER NOT NULL,
            tool_name VARCHAR(120) NOT NULL,
            input_json JSONB,
            output_json JSONB,
            status VARCHAR(20) NOT NULL DEFAULT 'RUNNING',
            latency_ms INTEGER,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """))
    op.execute(sa.text("""
        CREATE INDEX IF NOT EXISTS ix_agent_tool_call_run_turn
            ON agent_tool_call (llm_run_id, turn_number)
    """))



def downgrade() -> None:
    op.drop_index("ix_agent_tool_call_run_turn", table_name="agent_tool_call")
    op.drop_table("agent_tool_call")
    op.drop_constraint("fk_llm_run_parent_run", "llm_run", type_="foreignkey")
    op.drop_column("llm_run", "messages_history")
    op.drop_column("llm_run", "agent_type")
    op.drop_column("llm_run", "parent_llm_run_id")
