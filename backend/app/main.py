"""FastAPI application entrypoint and lifecycle management."""

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app import claim_cold_start, cold_start_sec_ctx
from app.api.router import api_v1_router
from app.api.v1.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.core.middleware import register_production_middleware
from app.db.session import dispose_engine

logger = logging.getLogger(__name__)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = settings_override or get_settings()
    configure_logging(log_level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting %s v%s (env=%s, default_madhhab=%s)",
            settings.APP_NAME,
            settings.APP_VERSION,
            settings.APP_ENV,
            settings.DEFAULT_MADHHAB,
        )
        yield
        dispose_engine()
        logger.info("Shutdown complete for %s", settings.APP_NAME)

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
        docs_url="/docs" if settings.APP_ENV != "production" else None,
        redoc_url="/redoc" if settings.APP_ENV != "production" else None,
    )

    if settings_override is not None:
        application.dependency_overrides[get_settings] = lambda: settings_override

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Admin-API-Key"],
    )

    register_production_middleware(application, settings)

    @application.middleware("http")
    async def request_id_middleware(request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        cold_token = cold_start_sec_ctx.set(claim_cold_start())
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            cold_start_sec_ctx.reset(cold_token)
            request_id_ctx.reset(token)

    register_exception_handlers(application)

    # Root health endpoints for container probes and load balancers
    application.include_router(health_router, tags=["health"])
    # Versioned API router
    application.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)

    return application


app = create_app()
