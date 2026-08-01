"""
Redis health check endpoint.

GET /health/redis — returns connection status, latency, and availability.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from app.core.redis import UpstashRedisClient, get_redis_dep

router = APIRouter()


@router.get("/health/redis")
async def redis_health(redis: UpstashRedisClient = Depends(get_redis_dep)):
    """Check Upstash Redis REST connectivity, latency, and availability."""
    available = redis.available
    connected = await redis.check_health()
    return {
        "status": "ok" if connected else "degraded",
        "available": available,
        "connected": connected,
        "latency_ms": redis.latency,
        "url_configured": bool(redis._url),
        "token_configured": bool(redis._token),
    }