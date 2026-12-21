"""Memory table lifecycle management: auto-create tables at app startup."""

import logging

logger = logging.getLogger(__name__)


async def ensure_memory_tables() -> None:
    """Create memory tables if they do not already exist.

    Called once during the application lifespan startup.  Uses
    checkfirst=True (the SQLAlchemy default for create_all) so this
    is safe to call on every restart — it is a no-op when the tables
    already exist.

    Fail-open: if the DB is unreachable at startup the error is logged
    but not re-raised so the rest of the application still starts.
    """
    try:
        from app.database import Base, engine
        from app.models.memory import (  # noqa: F401 — registers tables on Base.metadata
            InterviewEpisodicMemory,
            InterviewStructuredMemory,
        )

        tables = [
            InterviewStructuredMemory.__table__,
            InterviewEpisodicMemory.__table__,
        ]
        async with engine.begin() as conn:
            await conn.run_sync(
                Base.metadata.create_all,
                tables=tables,  # type: ignore[arg-type]
            )
        logger.info("Memory tables verified / created.")
    except Exception:  # noqa: BLE001
        logger.exception(
            "Could not create memory tables at startup — memory features will be degraded."
        )
