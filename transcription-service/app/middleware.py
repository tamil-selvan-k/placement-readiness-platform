from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from starlette.requests import Request
    from starlette.responses import Response
    from starlette.types import ASGIApp

logger = logging.getLogger(__name__)

# Paths exempt from authentication (for load balancer probes)
_EXEMPT_PATHS = {"/health", "/health/ready"}


class ServiceAuthMiddleware(BaseHTTPMiddleware):
    """Checks Authorization: Bearer <token> on all requests when configured.

    If service_auth_token is None (not configured), all requests pass through (dev mode).
    The /health and /health/ready endpoints are always exempt from auth.
    """

    def __init__(self, app: ASGIApp, auth_token: str | None = None) -> None:
        super().__init__(app)
        self._auth_token = auth_token

    async def dispatch(
        self, request: Request, call_next: object
    ) -> Response:
        if self._auth_token is not None:
            path = request.url.path.rstrip("/")
            if path not in _EXEMPT_PATHS:
                auth_header = request.headers.get("authorization", "")
                if not auth_header.startswith("Bearer "):
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Missing or invalid authorization header"},
                    )
                token = auth_header[7:]  # len("Bearer ") == 7
                if token != self._auth_token:
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Invalid authentication token"},
                    )

        response: Response = await call_next(request)  # type: ignore[operator]
        return response
