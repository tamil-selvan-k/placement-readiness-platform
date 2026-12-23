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

import base64
import collections
import ipaddress
import json
import logging
import time
import uuid

import redis.asyncio as aioredis
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings

logger = logging.getLogger(__name__)

# Path prefix that triggers the lower WebSocket limit.
_WS_PATH_PREFIX = "/interviews/"
_WS_PATH_SUFFIX = "/ws"

_WINDOW_SECONDS = 60

# VULN-07 fix: In-memory fallback limiter when Redis is unavailable.
# Conservative limit (20 RPM per IP) to prevent abuse while Redis is down.
_FALLBACK_LIMIT = 20
_FALLBACK_MAX_KEYS = 10_000
_fallback_buckets: dict[str, list[float]] = collections.defaultdict(list)


def _check_fallback_limit(key: str, limit: int) -> bool:
    """In-memory sliding-window check.  Returns True if the limit is exceeded."""
    now = time.monotonic()
    window_start = now - _WINDOW_SECONDS
    bucket = _fallback_buckets[key]
    # Prune entries outside the window
    _fallback_buckets[key] = [ts for ts in bucket if ts > window_start]
    bucket = _fallback_buckets[key]

    # Evict stale keys to bound memory growth during Redis outages.
    if len(_fallback_buckets) > _FALLBACK_MAX_KEYS:
        stale = [k for k, v in _fallback_buckets.items() if not v]
        for k in stale:
            del _fallback_buckets[k]

    if len(bucket) >= limit:
        return True
    bucket.append(now)
    return False


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window rate limiter backed by Redis.

    Skips rate limiting when the Redis client is unavailable (fail-open) so
    that a Redis outage does not take the API down.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()

        # Skip rate limiting entirely in test environment (E2E test suites hit
        # the same backend repeatedly from one IP and would otherwise self-rate-limit).
        if settings.ENVIRONMENT == "test":
            logger.debug("Rate limiting disabled (ENVIRONMENT=test)")
            return await call_next(request)

        # --- Determine which limit applies ---
        path = request.url.path
        is_ws_interview = path.startswith(_WS_PATH_PREFIX) and path.endswith(_WS_PATH_SUFFIX)

        if is_ws_interview:
            limit = settings.RATE_LIMIT_WS_RPM
            # Identify by stable user_id (sub claim) so token rotation can't
            # reset the counter; fall back to IP if the token is absent/malformed.
            token: str | None = (
                request.cookies.get("access_token") or request.query_params.get("token")
            )
            user_id = _user_id_from_token(token) if token else None
            key_id = f"ws:user:{user_id}" if user_id else f"ip:{_client_ip(request)}"
        else:
            limit = settings.RATE_LIMIT_DEFAULT_RPM
            key_id = f"ip:{_client_ip(request)}"

        redis_key = f"rl:{key_id}"

        try:
            redis: aioredis.Redis = _get_redis()
            exceeded = await _check_sliding_window(redis, redis_key, limit)
        except Exception:  # noqa: BLE001
            # VULN-07 fix: Use in-memory fallback limiter instead of failing
            # open, so that Redis unavailability does not permit unlimited traffic.
            logger.error(
                "Redis unavailable for rate limiting; activating in-memory fallback "
                "(limit=%d RPM) for key %s",
                _FALLBACK_LIMIT,
                key_id,
            )
            exceeded = _check_fallback_limit(key_id, _FALLBACK_LIMIT)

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
    """Return best-guess client IP, only trusting X-Forwarded-For from known proxy CIDRs.

    When TRUSTED_PROXY_CIDRS is empty (default), the peer address is returned
    directly — X-Forwarded-For is never trusted, preventing rate-limit bypass
    via spoofed headers.  Set TRUSTED_PROXY_CIDRS to your load-balancer CIDRs
    in production to enable header-based IP extraction.
    """
    settings = get_settings()
    peer_ip = request.client.host if request.client else "unknown"

    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded and settings.TRUSTED_PROXY_CIDRS:
        try:
            peer_addr = ipaddress.ip_address(peer_ip)
            trusted = any(
                peer_addr in ipaddress.ip_network(cidr, strict=False)
                for cidr in settings.TRUSTED_PROXY_CIDRS
            )
            if trusted:
                return forwarded.split(",")[0].strip()
        except ValueError:
            pass  # malformed peer IP or CIDR — fall through to peer_ip

    return peer_ip


def _get_redis() -> aioredis.Redis:
    """Return the shared Redis client from the dependency pool."""
    from app.dependencies import _get_redis_pool

    return _get_redis_pool()


def _user_id_from_token(token: str) -> str | None:
    """Extract the ``sub`` claim from a JWT without signature verification.

    Used only for rate-limit key derivation — the token is fully verified later
    by ``_authenticate_ws_token``.  Returns ``None`` on any parse failure.
    """
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload_b64 = parts[1]
        padding = 4 - len(payload_b64) % 4
        payload_b64 += "=" * (padding % 4)
        payload: dict[str, object] = json.loads(base64.b64decode(payload_b64))
        sub = payload.get("sub")
        return str(sub) if sub else None
    except Exception:  # noqa: BLE001
        return None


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
