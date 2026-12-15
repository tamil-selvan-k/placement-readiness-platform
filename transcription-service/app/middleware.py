from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

# Paths exempt from authentication (for load balancer probes)
_EXEMPT_PATHS = {"/health", "/health/ready"}


class ServiceAuthMiddleware:
    """Checks Authorization: Bearer <token> on all requests when configured.

    Implemented as a pure ASGI middleware (not BaseHTTPMiddleware) so that
    WebSocket upgrade requests (scope type "websocket") are also authenticated.
    BaseHTTPMiddleware short-circuits for non-HTTP scopes, leaving WebSocket
    endpoints completely unauthenticated.

    If service_auth_token is falsy (None or ""), all requests pass through (dev mode).
    The /health and /health/ready endpoints are always exempt from auth.
    """

    def __init__(self, app: ASGIApp, auth_token: str | None = None) -> None:
        self._app = app
        self._auth_token = auth_token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self._app(scope, receive, send)
            return

        if self._auth_token:
            path = scope.get("path", "").rstrip("/")
            if path not in _EXEMPT_PATHS:
                # Extract Authorization header from scope headers
                # (available for both HTTP and WebSocket upgrade requests)
                headers: dict[bytes, bytes] = dict(scope.get("headers", []))
                auth = headers.get(b"authorization", b"").decode()

                if not auth.startswith("Bearer "):
                    if scope["type"] == "http":
                        response = JSONResponse(
                            status_code=401,
                            content={"detail": "Missing or invalid authorization header"},
                        )
                        await response(scope, receive, send)
                    else:
                        # Consume the websocket.connect event before closing
                        await receive()
                        await send({"type": "websocket.close", "code": 1008})
                    return

                token = auth[7:]  # len("Bearer ") == 7
                if token != self._auth_token:
                    if scope["type"] == "http":
                        response = JSONResponse(
                            status_code=401,
                            content={"detail": "Invalid authentication token"},
                        )
                        await response(scope, receive, send)
                    else:
                        await receive()
                        await send({"type": "websocket.close", "code": 1008})
                    return

        await self._app(scope, receive, send)
