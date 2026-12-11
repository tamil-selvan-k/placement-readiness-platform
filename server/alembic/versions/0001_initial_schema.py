"""initial schema - 61 tables

Revision ID: 0001
Revises: None
Create Date: 2026-12-11
"""
from collections.abc import Sequence

from sqlalchemy import text

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Enable required PostgreSQL extensions
    op.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
    op.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    # Create all tables from SQLAlchemy metadata.
    # In production, run `alembic revision --autogenerate` against a live
    # database to produce per-table DDL.  This initial migration uses
    # metadata.create_all via the connection provided by Alembic.
    import app.models  # noqa: F401 — register all models
    from app.database import Base

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    import app.models  # noqa: F401
    from app.database import Base

    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)

    op.execute(text("DROP EXTENSION IF EXISTS vector"))
    op.execute(text("DROP EXTENSION IF EXISTS pgcrypto"))
