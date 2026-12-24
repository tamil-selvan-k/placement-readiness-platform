from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.dependencies import get_config, get_model_manager
from app.middleware import ServiceAuthMiddleware
from app.routers.http import router as http_router
from app.routers.ws import router as ws_router

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    config = get_config()
    logger.info("Transcription service starting")

    if config.warmup_on_startup:
        logger.info("Warming up model %s", config.model_id)
        manager = get_model_manager()
        wrapper = manager.get_model(config.model_id)
        with wrapper:
            logger.info("Model %s warmed up successfully", config.model_id)

    yield
    logger.info("Transcription service shutting down — unloading models")
    get_model_manager().unload_all()


def create_app() -> FastAPI:
    config = get_config()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    app = FastAPI(
        title="Placement Readiness Transcription Service",
        description="Whisper-powered speech-to-text for interview audio",
        version="0.3.0",
        lifespan=lifespan,
    )

    # Middleware is applied LIFO: the last-added middleware is the outermost
    # wrapper and therefore runs first on every request.
    # Add CORS first so it's inner; add ServiceAuth second so it's outer
    # (runs first) and gates both HTTP and WebSocket connections before CORS.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # P0-3: Service auth middleware — outermost wrapper, runs first
    app.add_middleware(ServiceAuthMiddleware, auth_token=config.service_auth_token)

    app.include_router(http_router)
    app.include_router(ws_router)

    return app
