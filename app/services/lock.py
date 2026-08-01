"""
Distributed lock service — backed by Upstash Redis REST API.

Prevents duplicate execution of:
- message send
- attachment upload
- conversation update
- friend accept

Uses SET NX EX pattern for lock acquisition.
"""

from __future__ import annotations

import uuid
from typing import Optional

from app.core.redis import get_redis
from app.logger import logger


class LockService:
    """Distributed lock using Upstash Redis REST (SET NX EX)."""

    def __init__(self) -> None:
        self._redis = get_redis()
        self._default_ttl: int = 30

    async def acquire(self, resource: str, ttl: Optional[int] = None) -> Optional[str]:
        """
        Try to acquire a distributed lock.

        Returns a lock token if successful, None if the lock is held.
        """
        ttl = ttl or self._default_ttl
        token = uuid.uuid4().hex
        key = self._redis._k(f"lock:{resource}")
        result = await self._redis.execute("SET", key, token, "NX", "EX", str(ttl))
        if result:
            return token
        return None

    async def release(self, resource: str, token: str) -> bool:
        """
        Release a distributed lock.

        Uses a Lua-style check-and-delete to ensure we only release our own lock.
        Since Upstash REST supports EVAL, we use a simple Lua script.
        """
        key = self._redis._k(f"lock:{resource}")
        script = "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end"
        result = await self._redis.execute("EVAL", script, "1", key, token)
        return bool(result)

    async def is_locked(self, resource: str) -> bool:
        """Check if a resource is currently locked."""
        key = self._redis._k(f"lock:{resource}")
        result = await self._redis.execute("GET", key)
        return result is not None

    async def extend(self, resource: str, token: str, ttl: Optional[int] = None) -> bool:
        """Extend a lock's TTL if we hold it."""
        ttl = ttl or self._default_ttl
        key = self._redis._k(f"lock:{resource}")
        script = "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('EXPIRE', KEYS[1], ARGV[2]) else return 0 end"
        result = await self._redis.execute("EVAL", script, "1", key, token, str(ttl))
        return bool(result)


class LockContext:
    """Async context manager for distributed locks."""

    def __init__(self, resource: str, ttl: int = 30):
        self._resource = resource
        self._ttl = ttl
        self._lock = LockService()
        self._token: Optional[str] = None

    async def __aenter__(self) -> bool:
        self._token = await self._lock.acquire(self._resource, self._ttl)
        return self._token is not None

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._token:
            await self._lock.release(self._resource, self._token)


lock_service = LockService()