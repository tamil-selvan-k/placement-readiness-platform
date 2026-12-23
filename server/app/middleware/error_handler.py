"""Standardised error-handling middleware.

Catches every unhandled exception that escapes the route handlers and formats
it as a consistent JSON error envelope::

    {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred.",
            "request_id": "<uuid>"
        }
    }

Domain exceptions (:class:`~app.exceptions.AppException` subclasses) are
re-raised immediately — they are handled by the exception handlers registered
in :mod:`app.exceptions` which already return the correct HTTP status code and
error body.

Stack traces are **never** included in the response body when
``Settings.SECURE_COOKIES`` is True (production mode).
"""

import logging
import traceback

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

log = logging.getLogger(__name__)


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """Outermost middleware — catches all unhandled exceptions.

    Domain exceptions (``AppException`` and subclasses) are allowed to
    propagate so the registered FastAPI exception handlers process them
    normally.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:  # noqa: BLE001
            from app.config import get_settings
            from app.exceptions import AppException

            # Let domain exceptions bubble up — FastAPI will catch them.
            if isinstance(exc, AppException):
                raise

            # Retrieve request ID set by RequestLoggingMiddleware (if present).
            request_id: str = getattr(request.state, "request_id", "unknown")

            settings = get_settings()
            if settings.ENVIRONMENT not in ("development", "test"):
                # Production: never leak internal details regardless of SECURE_COOKIES.
                message = "An unexpected error occurred."
            else:
                # Development/test: include condensed traceback in the message.
                tb = traceback.format_exc(limit=5)
                message = f"{type(exc).__name__}: {exc}\n\n{tb}"

            log.exception(
                "Unhandled exception on %s %s request_id=%s",
                request.method,
                request.url.path,
                request_id,
            )

            return JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": message,
                        "request_id": request_id,
                    }
                },
            )
