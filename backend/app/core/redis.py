"""
NeuraChat Redis Client
Async Redis connection pool for caching, sessions, pub/sub, and rate limiting.
"""

import json
import logging
from typing import Any, Optional, Union
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from redis.asyncio import Redis, ConnectionPool
from redis.exceptions import RedisError, ConnectionError as RedisConnectionError

from app.core.config import settings

logger = logging.getLogger(__name__)

# Global connection pool
_pool: Optional[ConnectionPool] = None
_redis: Optional[Redis] = None


async def get_redis_pool() -> ConnectionPool:
    """Initialize and return the Redis connection pool."""
    global _pool
    if _pool is None:
        _pool = aioredis.ConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=20,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            retry_on_timeout=True,
        )
        logger.info("Redis connection pool initialized")
    return _pool


async def get_redis() -> Redis:
    """Get a Redis client from the connection pool."""
    global _redis
    if _redis is None:
        pool = await get_redis_pool()
        _redis = aioredis.Redis(connection_pool=pool)
    return _redis


async def close_redis():
    """Close the Redis connection pool."""
    global _pool, _redis
    if _redis:
        await _redis.aclose()
        _redis = None
    if _pool:
        await _pool.aclose()
        _pool = None
    logger.info("Redis connections closed")


async def check_redis_connection() -> bool:
    """Health check for Redis connectivity."""
    try:
        client = await get_redis()
        await client.ping()
        return True
    except (RedisError, RedisConnectionError, Exception) as e:
        logger.error(f"Redis health check failed: {e}")
        return False


# ─── Cache Helpers ─────────────────────────────────────────────────────────────

class RedisCache:
    """High-level Redis cache abstraction with JSON serialization."""

    def __init__(self, prefix: str = "neurachat", ttl: int = settings.REDIS_CACHE_TTL):
        self.prefix = prefix
        self.default_ttl = ttl

    def _key(self, key: str) -> str:
        return f"{self.prefix}:{key}"

    async def get(self, key: str) -> Optional[Any]:
        """Get a value from cache, deserializing JSON."""
        client = await get_redis()
        value = await client.get(self._key(key))
        if value is None:
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value

    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
    ) -> bool:
        """Set a value in cache with optional TTL."""
        client = await get_redis()
        serialized = json.dumps(value) if not isinstance(value, str) else value
        return await client.set(
            self._key(key),
            serialized,
            ex=ttl or self.default_ttl,
        )

    async def delete(self, key: str) -> int:
        """Delete a key from cache."""
        client = await get_redis()
        return await client.delete(self._key(key))

    async def exists(self, key: str) -> bool:
        """Check if a key exists in cache."""
        client = await get_redis()
        return bool(await client.exists(self._key(key)))

    async def expire(self, key: str, ttl: int) -> bool:
        """Update TTL for an existing key."""
        client = await get_redis()
        return await client.expire(self._key(key), ttl)

    async def incr(self, key: str, amount: int = 1) -> int:
        """Increment a counter."""
        client = await get_redis()
        return await client.incrby(self._key(key), amount)

    async def get_many(self, keys: list[str]) -> dict[str, Any]:
        """Batch get multiple keys."""
        client = await get_redis()
        full_keys = [self._key(k) for k in keys]
        values = await client.mget(full_keys)
        result = {}
        for key, value in zip(keys, values):
            if value is not None:
                try:
                    result[key] = json.loads(value)
                except json.JSONDecodeError:
                    result[key] = value
        return result

    async def set_hash(self, key: str, mapping: dict, ttl: Optional[int] = None) -> bool:
        """Store a dict as a Redis hash."""
        client = await get_redis()
        full_key = self._key(key)
        await client.hset(full_key, mapping={k: json.dumps(v) for k, v in mapping.items()})
        if ttl or self.default_ttl:
            await client.expire(full_key, ttl or self.default_ttl)
        return True

    async def get_hash(self, key: str) -> dict:
        """Retrieve a Redis hash as a dict."""
        client = await get_redis()
        raw = await client.hgetall(self._key(key))
        result = {}
        for k, v in raw.items():
            try:
                result[k] = json.loads(v)
            except json.JSONDecodeError:
                result[k] = v
        return result


# ─── Rate Limiter ──────────────────────────────────────────────────────────────

class RateLimiter:
    """Sliding-window rate limiter backed by Redis."""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window = window_seconds

    async def is_allowed(self, identifier: str) -> tuple[bool, int, int]:
        """
        Check if the identifier is within rate limits.
        Returns (allowed, remaining, reset_in_seconds).
        """
        client = await get_redis()
        key = f"ratelimit:{identifier}"

        pipe = client.pipeline()
        pipe.incr(key)
        pipe.ttl(key)
        results = await pipe.execute()

        count = results[0]
        ttl = results[1]

        if count == 1:
            await client.expire(key, self.window)
            ttl = self.window

        allowed = count <= self.max_requests
        remaining = max(0, self.max_requests - count)
        reset_in = ttl if ttl > 0 else self.window

        return allowed, remaining, reset_in


# ─── Pub/Sub Manager ──────────────────────────────────────────────────────────

class PubSubManager:
    """Redis Pub/Sub for real-time events across workers."""

    async def publish(self, channel: str, message: Any) -> int:
        """Publish a message to a Redis channel."""
        client = await get_redis()
        payload = json.dumps(message) if not isinstance(message, str) else message
        return await client.publish(channel, payload)

    @asynccontextmanager
    async def subscribe(self, *channels: str):
        """Subscribe to one or more channels."""
        client = await get_redis()
        pubsub = client.pubsub()
        await pubsub.subscribe(*channels)
        try:
            yield pubsub
        finally:
            await pubsub.unsubscribe(*channels)
            await pubsub.aclose()


# Singletons
cache = RedisCache()
pubsub = PubSubManager()
