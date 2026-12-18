"""Middleware package — exports all Starlette middleware classes used by the app.

Python uses this package (directory/__init__.py) in preference to the legacy
``app/middleware.py`` module file when both exist in the same parent directory.
"""

# Re-export everything from each sub-module so existing imports continue to work:
#   from app.middleware import RequestIdMiddleware, SecurityHeadersMiddleware, ...

# Legacy classes kept here (not moved to sub-modules to minimise churn):
import uuid
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.middleware.error_handler import ErrorHandlerMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_logging import RequestLoggingMiddleware

# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------

_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'none'; "
        "frame-ancestors 'none'"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach security headers to every HTTP response.

    ``Strict-Transport-Security`` is added only when ``SECURE_COOKIES=True``
    (i.e. the deployment is behind HTTPS) so that HTTP-only internal deployments
    are not poisoned with an HSTS policy they cannot honour.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        from app.config import get_settings

        response = await call_next(request)
        for name, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        # V-08: HSTS — only advertise over HTTPS deployments.
        if get_settings().SECURE_COOKIES:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Generate a UUID request ID for every request.

    Sets ``request.state.request_id`` and echoes it in ``X-Request-Id``.
    Kept for backward compatibility — :class:`RequestLoggingMiddleware` also
    generates / propagates the request ID and can replace this middleware.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Honour caller-supplied ID; fall back to a fresh UUID4.
        request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response


class TenantContextMiddleware(BaseHTTPMiddleware):
    """Extract ``institution_id`` from JWT claims and store on request state."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request.state.institution_id = None

        cookie_token: str | None = request.cookies.get("access_token")
        auth_header: str | None = request.headers.get("authorization")
        raw_token: str | None = (
            cookie_token
            or (
                auth_header.removeprefix("Bearer ")
                if auth_header and auth_header.startswith("Bearer ")
                else None
            )
        )
        if raw_token:
            try:
                from app.services.auth import decode_token

                payload: dict[str, Any] = decode_token(raw_token)
                institution_id = payload.get("institution_id")
                if institution_id:
                    request.state.institution_id = institution_id
            except Exception:  # noqa: BLE001
                pass

        response = await call_next(request)
        return response


__all__ = [
    "SecurityHeadersMiddleware",
    "RequestIdMiddleware",
    "TenantContextMiddleware",
    "RequestLoggingMiddleware",
    "RateLimitMiddleware",
    "ErrorHandlerMiddleware",
]
