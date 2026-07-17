"""
NeuraChat - Production-Grade Real-Time AI Chat Assistant
Main FastAPI Application Entry Point
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.events import startup_handler, shutdown_handler
from app.core.logging import setup_logging
from app.core.middleware import (
    RequestIDMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.db.session import engine, create_tables
from app.services.ai.cache import warm_up_cache
from app.websocket.manager import websocket_manager

# Setup structured logging
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan handler for startup and shutdown."""
    logger.info("🚀 Starting NeuraChat AI Platform...")

    # Startup
    await startup_handler()
    await create_tables()
    await warm_up_cache()

    logger.info("✅ NeuraChat is ready to serve requests")
    yield

    # Shutdown
    logger.info("🛑 Shutting down NeuraChat...")
    await shutdown_handler()
    logger.info("✅ Shutdown complete")


def create_application() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        description=settings.PROJECT_DESCRIPTION,
        version=settings.VERSION,
        docs_url="/api/docs" if settings.ENVIRONMENT != "production" else None,
        redoc_url="/api/redoc" if settings.ENVIRONMENT != "production" else None,
        openapi_url="/api/openapi.json" if settings.ENVIRONMENT != "production" else None,
        lifespan=lifespan,
    )

    # --- Middleware (order matters) ---
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        RateLimitMiddleware,
        max_requests=settings.RATE_LIMIT_PER_MINUTE,
        window_seconds=60,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Process-Time"],
    )

    # --- Routers ---
    app.include_router(api_router, prefix=settings.API_V1_STR)

    # --- Prometheus metrics ---
    Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        should_respect_env_var=True,
        should_instrument_requests_inprogress=True,
        excluded_handlers=["/health", "/metrics"],
        env_var_name="ENABLE_METRICS",
        inprogress_name="neurachat_inprogress",
        inprogress_labels=True,
    ).instrument(app).expose(app, endpoint="/metrics")

    # --- Global exception handlers ---
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.exception(f"Unhandled exception: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "internal_server_error",
                "message": "An unexpected error occurred",
                "request_id": getattr(request.state, "request_id", None),
            },
        )

    @app.get("/health", tags=["Health"])
    async def health_check():
        """Health check endpoint for load balancers and orchestrators."""
        return {
            "status": "healthy",
            "version": settings.VERSION,
            "environment": settings.ENVIRONMENT,
        }

    @app.get("/ready", tags=["Health"])
    async def readiness_check():
        """Readiness check — verifies all dependencies are available."""
        from app.db.session import check_db_connection
        from app.core.redis import check_redis_connection
        from app.services.ai.chroma import check_chroma_connection

        db_ok = await check_db_connection()
        redis_ok = await check_redis_connection()
        chroma_ok = await check_chroma_connection()

        all_ok = db_ok and redis_ok and chroma_ok
        return JSONResponse(
            status_code=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "ready" if all_ok else "degraded",
                "checks": {
                    "database": "ok" if db_ok else "failed",
                    "redis": "ok" if redis_ok else "failed",
                    "chromadb": "ok" if chroma_ok else "failed",
                },
            },
        )

    return app


app = create_application()


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.ENVIRONMENT == "development",
        workers=settings.WORKERS if settings.ENVIRONMENT == "production" else 1,
        log_config=None,  # Use our custom logging
        access_log=False,
    )
