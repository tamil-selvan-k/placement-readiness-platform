"""Redis caching helpers.

Provides a simple read-through cache primitive that is used to reduce repeated
expensive database queries for dashboard and analytics endpoints.

Usage::

    from app.services.cache import cached
    from app.dependencies import get_redis

    redis = await get_redis()
    result = await cached(
        redis_client=redis,
        key=f"trainer_dashboard:{trainer_id}",
        ttl=60,
        fn=lambda: expensive_db_query(db, trainer_id),
    )
"""

import json
import logging
from collections.abc import Callable
from typing import Any

import redis.asyncio as aioredis

log = logging.getLogger(__name__)


async def cached(
    redis_client: aioredis.Redis,
    key: str,
    ttl: int,
    fn: Callable[[], Any],
) -> Any:
    """Return cached value from Redis or compute it via *fn* and store it.

    Args:
        redis_client: Async Redis client instance.
        key: Cache key string.
        ttl: Time-to-live in seconds for newly written entries.
        fn: Zero-argument callable (sync or async) that produces the value.
              The return value must be JSON-serialisable.

    Returns:
        The cached or freshly computed value.

    Notes:
        - Errors during cache reads/writes are logged and swallowed; the
          fallback is always a direct call to *fn*.
        - If *fn* is a coroutine function it is awaited automatically.
    """
    try:
        raw = await redis_client.get(key)
        if raw is not None:
            return json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        log.warning("Cache read failed for key=%s: %s", key, exc)

    # Cache miss — compute the value.
    import asyncio

    if asyncio.iscoroutinefunction(fn):
        value = await fn()
    else:
        value = await asyncio.to_thread(fn)

    try:
        await redis_client.setex(key, ttl, json.dumps(value))
    except Exception as exc:  # noqa: BLE001
        log.warning("Cache write failed for key=%s: %s", key, exc)

    return value


async def invalidate(redis_client: aioredis.Redis, key: str) -> None:
    """Remove a single cache entry.  Errors are logged and swallowed."""
    try:
        await redis_client.delete(key)
    except Exception as exc:  # noqa: BLE001
        log.warning("Cache invalidation failed for key=%s: %s", key, exc)


async def invalidate_pattern(redis_client: aioredis.Redis, pattern: str) -> int:
    """Remove all keys matching *pattern* (glob-style).

    Returns the number of keys deleted.  Uses SCAN to avoid blocking Redis.
    Keys are batched into groups of 100 per DEL command to reduce round-trips.
    Errors are logged and swallowed.
    """
    deleted = 0
    try:
        batch: list[str] = []
        async for key in redis_client.scan_iter(match=pattern, count=100):
            batch.append(key)
            if len(batch) >= 100:
                await redis_client.delete(*batch)
                deleted += len(batch)
                batch = []
        if batch:
            await redis_client.delete(*batch)
            deleted += len(batch)
    except Exception as exc:  # noqa: BLE001
        log.warning("Cache pattern invalidation failed for pattern=%s: %s", pattern, exc)
    return deleted
