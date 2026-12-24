"""FastAPI application factory and configuration."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.exceptions import register_exception_handlers
from app.middleware import (
    ErrorHandlerMiddleware,
    RateLimitMiddleware,
    RequestIdMiddleware,
    RequestLoggingMiddleware,
    SecurityHeadersMiddleware,
    TenantContextMiddleware,
)

# Platform version — kept in sync with VERSION and version.json's top-level version
_VERSION = "0.5.3"


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: start background tasks on startup, cancel on shutdown."""
    from app.services.memory_lifecycle import ensure_memory_tables
    from app.workers.arq_pool import close_arq_pool, get_arq_pool
    from app.workers.outbox_worker import run_outbox_worker
    from app.workers.report_pipeline_worker import run_report_pipeline_worker
    from app.workers.scan_worker import run_scan_worker

    # Ensure interview memory tables exist (fail-open — does not block startup).
    await ensure_memory_tables()

    # Initialise ARQ pool early so ws.py can enqueue jobs immediately.
    # Fails open — if Redis is unavailable the pool creation is retried lazily
    # on first enqueue; the recovery worker acts as a safety net in that case.
    try:
        await get_arq_pool()
    except Exception:
        logging.getLogger(__name__).warning(
            "ARQ pool init failed; pipeline jobs will use recovery worker",
            exc_info=True,
        )

    outbox_task = asyncio.create_task(run_outbox_worker(), name="outbox-worker")
    scan_task = asyncio.create_task(run_scan_worker(), name="scan-worker")
    pipeline_task = asyncio.create_task(run_report_pipeline_worker(), name="report-pipeline-worker")

    yield  # --- application is running ---

    outbox_task.cancel()
    scan_task.cancel()
    pipeline_task.cancel()
    with suppress(asyncio.CancelledError):
        await outbox_task
    with suppress(asyncio.CancelledError):
        await scan_task
    with suppress(asyncio.CancelledError):
        await pipeline_task

    await close_arq_pool()

    # Close any persistent LLM adapter HTTP clients
    from app.services.llm import _adapter_registry
    for adapter in _adapter_registry:
        with suppress(Exception):
            await adapter.close()
    _adapter_registry.clear()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title="AI Placement Readiness Platform API",
        description="Backend API for the AI Placement Readiness & Interview Platform",
        version=_VERSION,
        lifespan=lifespan,
    )

    # -------------------------------------------------------------------------
    # Middleware registration order
    # In Starlette, the LAST middleware added is the FIRST to process a request
    # (it becomes the outermost wrapper in the ASGI stack).
    #
    # Desired execution order (outermost → innermost):
    #   ErrorHandler → RateLimit → RequestLogging → CORS → SecurityHeaders
    #   → RequestId → TenantContext → route handler
    #
    # So we add them in REVERSE execution order:
    # -------------------------------------------------------------------------
    application.add_middleware(TenantContextMiddleware)       # innermost
    application.add_middleware(RequestIdMiddleware)
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
        expose_headers=["X-Request-Id"],
    )
    application.add_middleware(RequestLoggingMiddleware)
    application.add_middleware(RateLimitMiddleware)
    application.add_middleware(ErrorHandlerMiddleware)        # outermost

    register_exception_handlers(application)

    # Register routers
    from app.routers.auth import router as auth_router
    from app.routers.credits import router as credits_router
    from app.routers.files import router as files_router
    from app.routers.institutions import router as institutions_router
    from app.routers.internal import router as internal_router
    from app.routers.interview_config import router as interview_config_router
    from app.routers.interviews import router as interviews_router
    from app.routers.keys import router as keys_router
    from app.routers.reports import router as reports_router
    from app.routers.sessions import entitlements_router
    from app.routers.sessions import router as sessions_router
    from app.routers.transcription_proxy import router as transcription_proxy_router
    from app.routers.users import router as users_router
    from app.routers.ws import router as ws_router

    application.include_router(auth_router)
    application.include_router(files_router)
    application.include_router(users_router)
    application.include_router(institutions_router)
    application.include_router(sessions_router)
    application.include_router(keys_router)
    application.include_router(entitlements_router)
    application.include_router(credits_router)
    application.include_router(interview_config_router)
    application.include_router(interviews_router)
    application.include_router(reports_router)
    application.include_router(ws_router)
    application.include_router(transcription_proxy_router)
    application.include_router(internal_router)

    return application


app = create_app()


@app.get("/")
async def root() -> dict[str, Any]:
    return {"status": "ok", "service": "placement-readiness-platform-api"}


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "version": _VERSION}
