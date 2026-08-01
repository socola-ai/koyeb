"""
Rate limiting service — backed by Upstash Redis REST API.

Redis-based sliding window rate limiting for:
- login, oauth callback
- message sending, file upload
- friend request, search

Configurable via environment variables.
"""

from __future__ import annotations

import time
from typing import Dict, Optional

from app.core.redis import get_redis
from app.config import config
from app.logger import logger


class RateLimitService:
    """Redis-based rate limiter using INCR + EXPIRE."""

    def __init__(self) -> None:
        self._redis = get_redis()
        self._default_limit: int = int(getattr(config, "REDIS_RATE_LIMIT_MAX", 100))
        self._default_window: int = int(getattr(config, "REDIS_RATE_LIMIT_WINDOW", 60))

    async def check(self, key: str, limit: Optional[int] = None, window: Optional[int] = None) -> Dict:
        """
        Check rate limit for a key.

        Returns:
            {"allowed": bool, "remaining": int, "resetAt": int}
        """
        limit = limit or self._default_limit
        window = window or self._default_window

        if not self._redis.available:
            # Redis unavailable — allow all requests
            return {"allowed": True, "remaining": limit, "resetAt": 0}

        rk = self._redis._k(f"ratelimit:{key}")
        results = await self._redis.execute_pipeline([
            ("INCR", rk),
            ("EXPIRE", rk, str(window)),
        ])

        if not results or len(results) < 1:
            return {"allowed": True, "remaining": limit, "resetAt": 0}

        count = int(results[0]) if results[0] else 0
        ttl_result = await self._redis.execute("TTL", rk)
        ttl = int(ttl_result) if ttl_result and int(ttl_result) > 0 else window

        return {
            "allowed": count <= limit,
            "remaining": max(0, limit - count),
            "resetAt": int(time.time() * 1000) + ttl * 1000,
        }

    async def check_login(self, identifier: str) -> Dict:
        """Rate limit for login attempts."""
        return await self.check(f"login:{identifier}", limit=10, window=60)

    async def check_oauth_callback(self, identifier: str) -> Dict:
        """Rate limit for OAuth callbacks."""
        return await self.check(f"oauth:{identifier}", limit=10, window=60)

    async def check_message_send(self, user_id: str) -> Dict:
        """Rate limit for message sending."""
        return await self.check(f"message:{user_id}", limit=60, window=60)

    async def check_file_upload(self, user_id: str) -> Dict:
        """Rate limit for file uploads."""
        return await self.check(f"upload:{user_id}", limit=20, window=60)

    async def check_friend_request(self, user_id: str) -> Dict:
        """Rate limit for friend requests."""
        return await self.check(f"friend_request:{user_id}", limit=20, window=60)

    async def check_search(self, user_id: str) -> Dict:
        """Rate limit for search."""
        return await self.check(f"search:{user_id}", limit=30, window=60)


rate_limit_service = RateLimitService()