"""Request-scoped middleware: request-id generation, security headers, tenant context."""

import uuid
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

# ---------------------------------------------------------------------------
# Security headers applied to every response
# ---------------------------------------------------------------------------

_SECURITY_HEADERS: dict[str, str] = {
    # Prevent MIME-type sniffing
    "X-Content-Type-Options": "nosniff",
    # Disallow embedding in iframes — phishing / clickjacking protection
    "X-Frame-Options": "DENY",
    # Limit referrer info leaked to third-party sites
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Restrict browser features (camera/mic only via explicit grant, etc.)
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # Content-Security-Policy for an API: no HTML rendering, no inline scripts
    # connect-src must list WebSocket origins when the React app is added.
    "Content-Security-Policy": (
        "default-src 'none'; "
        "frame-ancestors 'none'"
    ),
    # Cross-Origin resource isolation
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach security headers to every HTTP response.

    Headers are set here (not in CORS) so they appear on all responses,
    including error responses, regardless of whether the request is cross-origin.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for name, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Generate a UUID request ID for every request.

    Sets ``request.state.request_id`` and returns it in the
    ``X-Request-Id`` response header so callers can correlate logs.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response


class TenantContextMiddleware(BaseHTTPMiddleware):
    """Extract ``institution_id`` from JWT claims (if present) and set it on
    ``request.state.institution_id`` for downstream tenant-scoped queries.

    This middleware runs after authentication and silently skips if no JWT
    payload is available (e.g. unauthenticated endpoints).
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Default to None; downstream code can check request.state.institution_id
        request.state.institution_id = None

        # Try to extract institution_id from the JWT — check cookie first, then header
        cookie_token: str | None = request.cookies.get("access_token")
        auth_header: str | None = request.headers.get("authorization")
        raw_token: str | None = (
            cookie_token
            or (auth_header.removeprefix("Bearer ") if auth_header and auth_header.startswith("Bearer ") else None)
        )
        if raw_token:
            token = raw_token
            try:
                from app.services.auth import decode_token

                payload: dict[str, Any] = decode_token(token)
                institution_id = payload.get("institution_id")
                if institution_id:
                    request.state.institution_id = institution_id
            except Exception:
                # If the token is invalid, the auth dependency will handle it later.
                pass

        response = await call_next(request)
        return response
