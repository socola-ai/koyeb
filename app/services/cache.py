from __future__ import annotations
import asyncio, json
from typing import Any, Callable, Optional
from app.core.redis import get_redis
from app.config import config

class CacheService:
    def __init__(self):
        self._redis = get_redis()
        self._ttl = int(getattr(config, "REDIS_CACHE_TTL", 300))
    async def get(self, key):
        raw = await self._redis.execute("GET", self._redis._k(f"cache:{key}"))
        if raw is None: return None
        try: return json.loads(raw)
        except: return raw
    async def set(self, key, value, ttl=None):
        ttl = ttl or self._ttl
        r = await self._redis.execute("SET", self._redis._k(f"cache:{key}"), json.dumps(value), "EX", str(ttl))
        return r is not None
    async def delete(self, key):
        r = await self._redis.execute("DEL", self._redis._k(f"cache:{key}"))
        return bool(r)
    async def invalidate_pattern(self, pattern):
        deleted = 0
        cursor = "0"
        fp = self._redis._k(f"cache:{pattern}")
        while True:
            r = await self._redis.execute("SCAN", cursor, "MATCH", fp, "COUNT", "100")
            if not r or not isinstance(r, list) or len(r) < 2: break
            cursor = r[0]
            keys = r[1]
            if keys:
                await self._redis.execute("DEL", *keys)
                deleted += len(keys)
            if cursor == "0": break
        return deleted
    async def get_or_set(self, key, factory, ttl=None):
        cached = await self.get(key)
        if cached is not None: return cached
        lk = self._redis._k(f"cache_lock:{key}")
        got = await self._redis.execute("SET", lk, "1", "EX", "10", "NX")
        if got:
            try:
                v = await factory() if asyncio.iscoroutinefunction(factory) else factory()
                await self.set(key, v, ttl)
                return v
            finally:
                await self._redis.execute("DEL", lk)
        else:
            await asyncio.sleep(0.1)
            return await self.get(key)
    def _run_async(self, coro):
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                f = asyncio.ensure_future(coro)
                return loop.run_until_complete(asyncio.wait_for(f, timeout=self._redis._timeout))
        except RuntimeError: pass
        return asyncio.run(coro)
    def get_sync(self, key): return self._run_async(self.get(key))
    def set_sync(self, key, value, ttl=None): return self._run_async(self.set(key, value, ttl))
    def delete_sync(self, key): return self._run_async(self.delete(key))

cache_service = CacheService()
