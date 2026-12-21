"""Request-logging middleware.

Responsibilities:
- Generate/propagate ``X-Request-ID`` (UUID4 if not present in request headers).
- Log method, path, status_code, and duration_ms at INFO level.
- Set ``X-Request-ID`` on the response.
- Skip logging (but still propagate ID) for ``/health`` and ``/`` paths.
- Expose the current request ID via a module-level ``ContextVar`` for structured logging.
"""

import logging
import re
import time
import uuid
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

log = logging.getLogger("app.access")

# ContextVar storing the request ID for the current async task / coroutine chain.
request_id_var: ContextVar[str] = ContextVar("request_id", default="")


def get_request_id() -> str:
    """Return the request ID for the current request, or an empty string outside a request context."""
    return request_id_var.get()

# Paths exempt from access logging (still get a request ID)
_SKIP_LOG_PATHS: frozenset[str] = frozenset({"/", "/health"})

# Query params that must never appear in logs (e.g. WebSocket auth fallback)
_REDACT_PARAMS: frozenset[str] = frozenset({"token", "access_token"})


def _redact_url(url: str) -> str:
    """Strip sensitive query parameters from a URL string before logging."""
    if "?" not in url:
        return url
    path, _, query = url.partition("?")
    kept: list[str] = []
    for part in query.split("&"):
        key = part.split("=", 1)[0]
        if key in _REDACT_PARAMS:
            kept.append(f"{key}=REDACTED")
        else:
            kept.append(part)
    return f"{path}?{'&'.join(kept)}"


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every inbound request and attach ``X-Request-Id`` to responses.

    Uses the caller-supplied ``X-Request-Id`` header when present (facilitating
    distributed tracing); otherwise generates a fresh UUID4 and stores it on
    ``request.state.request_id`` for downstream handlers.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # 1. Resolve request ID — sanitise caller-supplied value to prevent log injection
        raw_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        request_id = re.sub(r"[\r\n\x00-\x1f\x7f]", "", raw_id)[:64] or str(uuid.uuid4())
        request.state.request_id = request_id
        # Propagate request ID to the current async task context for structured logging
        request_id_var.set(request_id)

        # 2. Time the downstream call
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)

        # 3. Attach ID to response
        response.headers["X-Request-Id"] = request_id

        # 4. Log (skip noisy health/root paths)
        if request.url.path not in _SKIP_LOG_PATHS:
            log.info(
                "%s %s %d %.1fms request_id=%s",
                request.method,
                _redact_url(str(request.url)),
                response.status_code,
                duration_ms,
                request_id,
            )

        return response
