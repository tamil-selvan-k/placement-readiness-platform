"""ARQ connection pool — shared singleton for enqueuing jobs.

Initialised in the FastAPI lifespan (startup) and closed on shutdown.
Import get_arq_pool() wherever you need to enqueue a job.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from arq import ArqRedis

log = logging.getLogger(__name__)

_pool: ArqRedis | None = None
_init_lock = asyncio.Lock()


async def get_arq_pool() -> ArqRedis:
    """Return the shared ARQ pool, creating it on first call."""
    global _pool  # noqa: PLW0603
    if _pool is None:
        async with _init_lock:
            if _pool is None:
                await _init_arq_pool()
    assert _pool is not None  # noqa: S101
    return _pool


async def _init_arq_pool() -> None:
    global _pool  # noqa: PLW0603
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.config import get_settings

    settings = get_settings()
    redis_url = settings.REDIS_URL
    log.info("ARQ pool: connecting to %s", redis_url)
    _pool = await create_pool(RedisSettings.from_dsn(redis_url))
    log.info("ARQ pool ready")


async def close_arq_pool() -> None:
    """Close the shared ARQ pool on application shutdown."""
    global _pool  # noqa: PLW0603
    if _pool is not None:
        await _pool.aclose()
        _pool = None
        log.info("ARQ pool closed")
