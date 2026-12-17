"""Redis-backed sliding-window rate limiter middleware.

Default limits (configurable via :class:`app.config.Settings`):
- 100 requests/minute per client IP for all HTTP endpoints.
- 10 connections/minute per authenticated user for the interview WebSocket path.

Algorithm: sliding window using Redis sorted sets.
  ZADD  key  <now_ns>  <uuid>
  ZREMRANGEBYSCORE  key  0  <window_start_ns>
  ZCARD  key
  EXPIRE  key  60

Returns 429 with ``Retry-After: 60`` when the limit is exceeded.
"""

import time
import uuid

import redis.asyncio as aioredis
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings

# Path prefix that triggers the lower WebSocket limit.
_WS_PATH_PREFIX = "/interviews/"
_WS_PATH_SUFFIX = "/ws"

_WINDOW_SECONDS = 60


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window rate limiter backed by Redis.

    Skips rate limiting when the Redis client is unavailable (fail-open) so
    that a Redis outage does not take the API down.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()

        # --- Determine which limit applies ---
        path = request.url.path
        is_ws_interview = path.startswith(_WS_PATH_PREFIX) and path.endswith(_WS_PATH_SUFFIX)

        if is_ws_interview:
            limit = settings.RATE_LIMIT_WS_RPM
            # For WS endpoints try to identify by user; fall back to IP.
            token: str | None = request.query_params.get("token")
            key_id = f"ws:{token}" if token else f"ip:{_client_ip(request)}"
        else:
            limit = settings.RATE_LIMIT_DEFAULT_RPM
            key_id = f"ip:{_client_ip(request)}"

        redis_key = f"rl:{key_id}"

        try:
            redis: aioredis.Redis = _get_redis()
            exceeded = await _check_sliding_window(redis, redis_key, limit)
        except Exception:  # noqa: BLE001
            # Fail open — if Redis is unreachable, let the request through.
            exceeded = False

        if exceeded:
            return Response(
                content=(
                    '{"error":{"code":"RATE_LIMIT_EXCEEDED",'
                    '"message":"Too many requests — please slow down."}}'
                ),
                status_code=429,
                headers={
                    "Retry-After": str(_WINDOW_SECONDS),
                    "Content-Type": "application/json",
                },
            )

        return await call_next(request)


def _client_ip(request: Request) -> str:
    """Return the best-guess client IP address."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _get_redis() -> aioredis.Redis:
    """Return the shared Redis client from the dependency pool."""
    from app.dependencies import _get_redis_pool

    return _get_redis_pool()


async def _check_sliding_window(
    redis: aioredis.Redis,
    key: str,
    limit: int,
) -> bool:
    """Execute sliding-window logic and return True if the limit is exceeded."""
    now_ns = int(time.time() * 1_000_000)  # microseconds for precision
    window_start_ns = now_ns - (_WINDOW_SECONDS * 1_000_000)
    member = str(uuid.uuid4())

    async with redis.pipeline(transaction=True) as pipe:
        pipe.zremrangebyscore(key, 0, window_start_ns)
        pipe.zadd(key, {member: now_ns})
        pipe.zcard(key)
        pipe.expire(key, _WINDOW_SECONDS + 1)
        results = await pipe.execute()

    count: int = results[2]
    return count > limit
