"""
NeuraChat Application Events
Startup and shutdown handlers for connection pools and background services.
"""

import logging
from app.core.redis import get_redis_pool, close_redis

logger = logging.getLogger(__name__)


async def startup_handler():
    """Initialize all services on application startup."""
    logger.info("Initializing Redis connection pool...")
    await get_redis_pool()

    logger.info("Startup complete.")


async def shutdown_handler():
    """Gracefully close all connections on shutdown."""
    logger.info("Closing Redis connections...")
    await close_redis()
    logger.info("Shutdown complete.")
