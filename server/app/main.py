"""FastAPI application factory and configuration."""

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.exceptions import register_exception_handlers
from app.middleware import RequestIdMiddleware, TenantContextMiddleware


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title="AI Placement Readiness Platform API",
        description="Backend API for the AI Placement Readiness & Interview Platform",
        version="0.1.0",
    )

    # Middleware is applied in reverse order (last added runs first).
    # CORSMiddleware runs outermost, then RequestId, then TenantContext.
    application.add_middleware(TenantContextMiddleware)
    application.add_middleware(RequestIdMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    # Register routers
    from app.routers.auth import router as auth_router
    from app.routers.credits import router as credits_router
    from app.routers.files import router as files_router
    from app.routers.institutions import router as institutions_router
    from app.routers.interview_config import router as interview_config_router
    from app.routers.interviews import router as interviews_router
    from app.routers.keys import router as keys_router
    from app.routers.sessions import entitlements_router
    from app.routers.sessions import router as sessions_router
    from app.routers.users import router as users_router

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

    return application


app = create_app()


@app.get("/")
async def root() -> dict[str, Any]:
    return {"status": "ok", "service": "placement-readiness-platform-api"}


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "healthy"}
