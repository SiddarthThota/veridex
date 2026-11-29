"""Redis client and connection management."""

import redis.asyncio as aioredis
from redis.asyncio import Redis

from app.common.config import get_settings
from app.common.logging import get_logger

logger = get_logger("veridex.redis")
_redis_client: Redis | None = None


async def get_redis_client() -> Redis:
    """Get or initialize the global async Redis client."""
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(  # type: ignore[no-untyped-call]
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_timeout=3.0,
            socket_connect_timeout=3.0,
            retry_on_timeout=True,
        )
    return _redis_client


async def close_redis() -> None:
    """Close the global Redis client connection pool."""
    global _redis_client
    if _redis_client is not None:
        try:
            await _redis_client.aclose()
        except Exception as exc:
            logger.debug("Error closing Redis client: %s", exc)
        finally:
            _redis_client = None


async def check_redis_health() -> bool:
    """Check if Redis is healthy and accepting commands."""
    try:
        client = await get_redis_client()
        pong = await client.ping()
        return bool(pong)
    except Exception as exc:
        logger.warning("Redis health check failed: %s", exc)
        return False


async def blacklist_token(token: str, expire_seconds: int) -> None:
    """Add a JWT or session token to the revocation blacklist."""
    try:
        client = await get_redis_client()
        await client.setex(f"blacklist:{token}", expire_seconds, "revoked")
    except Exception as exc:
        logger.error("Failed to blacklist token in Redis: %s", exc)


async def is_token_blacklisted(token: str) -> bool:
    """Check if a token has been revoked."""
    try:
        client = await get_redis_client()
        result = await client.get(f"blacklist:{token}")
        return result is not None
    except Exception as exc:
        logger.warning("Failed to check token blacklist in Redis (fail-open): %s", exc)
        return False
