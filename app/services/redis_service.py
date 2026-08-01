"""
Redis service — Upstash Redis REST API only.

This module replaces the old redis.asyncio-based service with an
Upstash REST API client. It maintains the EXACT same interface that
all existing modules (socket_module, jwt_service, user_service, health
routes, app/__init__) depend on.

NO redis:// connections. NO redis.asyncio. NO aioredis. NO redis-py.
ONLY Upstash REST API via HTTP.

Environment variables:
    UPSTASH_REDIS_REST_URL
    UPSTASH_REDIS_REST_TOKEN
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.config import config
from app.logger import logger
from app.core.redis import get_redis


class RedisService:
    """
    Drop-in replacement for the old redis.asyncio-based RedisService.

    All public methods preserve the same signatures and return types.
    Internally delegates to the UpstashRedisClient singleton.
    """

    def __init__(self):
        self._redis = get_redis()
        self._prefix = self._redis.prefix
        self.connected = False
        self.pubsub_handlers: Dict[str, set] = {}
        self._subscribed_channels: set = set()
        self._pubsub_task: Optional[asyncio.Task] = None

    # -- key helper ---------------------------------------------------------

    def _k(self, key: str) -> str:
        return f"{self._prefix}{key}"

    # -- lifecycle ----------------------------------------------------------

    def _connect(self):
        """Sync init — just marks as available; real connection is lazy."""
        self.connected = self._redis.available

    async def connect(self) -> bool:
        """Async connect — validates Upstash REST connectivity."""
        result = await self._redis.connect()
        self.connected = result
        return result

    async def disconnect(self) -> None:
        """Disconnect from Upstash REST."""
        await self._redis.disconnect()
        self.connected = False
        self._subscribed_channels.clear()
        self.pubsub_handlers.clear()
        self._pubsub_task = None

    def is_connected(self) -> bool:
        return self.connected

    async def check_health(self) -> bool:
        result = await self._redis.check_health()
        self.connected = result
        return result

    # -- safe wrapper -------------------------------------------------------

    async def _safe(self, fn, fallback=None):
        """Execute a coroutine, returning fallback on error."""
        try:
            if not self._redis.available:
                await self.connect()
                if not self.connected:
                    return fallback
            result = await fn()
            return result if result is not None else fallback
        except Exception as exc:
            logger.error(f"Redis op failed: {exc}")
            self.connected = False
            return fallback

    # -- sync helper (for jwt_service which calls *_sync methods) -----------

    def _run_async(self, coro):
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                future = asyncio.ensure_future(coro)
                return loop.run_until_complete(asyncio.wait_for(future, timeout=self._redis._timeout))
        except RuntimeError:
            pass
        return asyncio.run(coro)

    # -- presence -----------------------------------------------------------

    async def set_user_online(self, uid, sid):
        ttl = int(getattr(config, "REDIS_PRESENCE_TTL", 120))
        k = self._k
        now = datetime.utcnow().isoformat()

        async def _do():
            await self._redis.execute_pipeline([
                ("SADD", k("online:users"), str(uid)),
                ("SADD", k(f"user:{uid}:sockets"), str(sid)),
                ("SET", k(f"socket:{sid}:user"), str(uid), "EX", str(ttl)),
                ("HSET", k(f"user:{uid}:status"), "isOnline", "true", "lastSeen", now),
                ("EXPIRE", k(f"user:{uid}:status"), str(ttl)),
            ])

        await self._safe(_do)

    async def set_user_offline(self, uid, sid):
        k = self._k

        async def _do():
            await self._redis.execute_pipeline([
                ("SREM", k(f"user:{uid}:sockets"), str(sid)),
                ("DEL", k(f"socket:{sid}:user")),
            ])
            remaining = await self._redis.execute("SCARD", k(f"user:{uid}:sockets"))
            if not remaining or int(remaining) == 0:
                now = datetime.utcnow().isoformat()
                await self._redis.execute_pipeline([
                    ("SREM", k("online:users"), str(uid)),
                    ("DEL", k(f"user:{uid}:sockets")),
                    ("HSET", k(f"user:{uid}:status"), "isOnline", "false", "lastSeen", now),
                    ("EXPIRE", k(f"user:{uid}:status"), "3600"),
                ])

        await self._safe(_do)

    async def refresh_presence(self, uid, sid):
        ttl = int(getattr(config, "REDIS_PRESENCE_TTL", 120))
        k = self._k

        async def _do():
            await self._redis.execute_pipeline([
                ("EXPIRE", k(f"socket:{sid}:user"), str(ttl)),
                ("EXPIRE", k(f"user:{uid}:status"), str(ttl)),
            ])

        await self._safe(_do)

    async def is_user_online(self, uid):
        async def _do():
            return await self._redis.execute("SISMEMBER", self._k("online:users"), str(uid))

        return await self._safe(_do, False)

    async def get_online_users(self):
        async def _do():
            result = await self._redis.execute("SMEMBERS", self._k("online:users"))
            return list(result) if result else []

        return await self._safe(_do, [])

    async def get_user_sockets(self, uid):
        async def _do():
            result = await self._redis.execute("SMEMBERS", self._k(f"user:{uid}:sockets"))
            return list(result) if result else []

        return await self._safe(_do, [])

    async def get_user_id_by_socket(self, sid):
        async def _do():
            result = await self._redis.execute("GET", self._k(f"socket:{sid}:user"))
            return str(result) if result else None

        return await self._safe(_do, None)

    async def get_user_status(self, uid):
        if not self._redis.available:
            return {"isOnline": False, "lastSeen": datetime.utcnow()}
        try:
            result = await self._redis.execute("HGETALL", self._k(f"user:{uid}:status"))
            if not result or not isinstance(result, dict):
                return {"isOnline": False, "lastSeen": datetime.utcnow()}
            last_seen = result.get("lastSeen")
            return {
                "isOnline": result.get("isOnline") == "true",
                "lastSeen": datetime.fromisoformat(last_seen) if last_seen else datetime.utcnow(),
            }
        except Exception:
            return {"isOnline": False, "lastSeen": datetime.utcnow()}

    # -- sessions -----------------------------------------------------------

    async def set_session(self, sid, data, ttl=None):
        ttl = ttl or int(getattr(config, "REDIS_SESSION_TTL", 86400))
        serialised = json.dumps(data)
        await self._safe(lambda: self._redis.execute("SET", self._k(f"session:{sid}"), serialised, "EX", str(ttl)))

    def set_session_sync(self, sid, data, ttl=None):
        return self._run_async(self.set_session(sid, data, ttl))

    async def get_session(self, sid):
        async def _do():
            raw = await self._redis.execute("GET", self._k(f"session:{sid}"))
            return json.loads(raw) if raw else None

        return await self._safe(_do, None)

    async def delete_session(self, sid):
        await self._safe(lambda: self._redis.execute("DEL", self._k(f"session:{sid}")))

    def delete_session_sync(self, sid):
        return self._run_async(self.delete_session(sid))

    # -- rate limiting ------------------------------------------------------

    async def check_rate_limit(self, key, limit=None, window=None):
        limit = limit or int(getattr(config, "REDIS_RATE_LIMIT_MAX", 100))
        window = window or int(getattr(config, "REDIS_RATE_LIMIT_WINDOW", 60))
        if not self._redis.available:
            return {"allowed": True, "remaining": limit, "resetAt": 0}
        try:
            rk = self._k(f"ratelimit:{key}")
            results = await self._redis.execute_pipeline([
                ("INCR", rk),
                ("EXPIRE", rk, str(window)),
            ])
            count = int(results[0]) if results and results[0] else 0
            ttl_result = await self._redis.execute("TTL", rk)
            ttl = int(ttl_result) if ttl_result and int(ttl_result) > 0 else window
            return {
                "allowed": count <= limit,
                "remaining": max(0, limit - count),
                "resetAt": int(time.time() * 1000) + ttl * 1000,
            }
        except Exception as exc:
            logger.error(f"Rate limit failed: {exc}")
            return {"allowed": True, "remaining": limit, "resetAt": 0}

    # -- message dedup ------------------------------------------------------

    async def check_and_set_message_dedup(self, cid, ttl=60):
        async def _do():
            result = await self._redis.execute("SET", self._k(f"msg:dedup:{cid}"), "1", "EX", str(ttl), "NX")
            return bool(result)

        return await self._safe(_do, True)

    # -- typing -------------------------------------------------------------

    async def set_typing(self, cid, uid, ttl=None):
        ttl = ttl or int(getattr(config, "REDIS_TYPING_TTL", 5))
        await self._safe(lambda: self._redis.execute("SET", self._k(f"typing:{cid}:{uid}"), "1", "EX", str(ttl)))

    async def clear_typing(self, cid, uid):
        await self._safe(lambda: self._redis.execute("DEL", self._k(f"typing:{cid}:{uid}")))

    async def get_typing_users(self, cid):
        async def _do():
            users = []
            cursor = "0"
            pattern = self._k(f"typing:{cid}:*")
            while True:
                result = await self._redis.execute("SCAN", cursor, "MATCH", pattern, "COUNT", "100")
                if not result or not isinstance(result, list) or len(result) < 2:
                    break
                cursor = result[0]
                keys = result[1]
                for key in keys:
                    parts = str(key).split(":")
                    if len(parts) >= 4:
                        users.append(parts[-1])
                if cursor == "0":
                    break
            return users

        return await self._safe(_do, [])

    # -- unread counters ----------------------------------------------------

    async def set_unread_count(self, uid, cid, count):
        await self._safe(lambda: self._redis.execute("HSET", self._k(f"unread:{uid}"), str(cid), str(count)))

    async def get_unread_count(self, uid, cid):
        async def _do():
            result = await self._redis.execute("HGET", self._k(f"unread:{uid}"), str(cid))
            return int(result) if result else 0

        return await self._safe(_do, 0)

    async def get_all_unread_counts(self, uid):
        async def _do():
            result = await self._redis.execute("HGETALL", self._k(f"unread:{uid}"))
            if not result or not isinstance(result, dict):
                return {}
            return {k: int(v) for k, v in result.items()}

        return await self._safe(_do, {})

    async def clear_unread_count(self, uid, cid):
        await self._safe(lambda: self._redis.execute("HDEL", self._k(f"unread:{uid}"), str(cid)))

    # -- pub/sub (polling-based for Upstash REST) ---------------------------

    async def publish(self, channel, message):
        if not self._redis.available:
            return
        try:
            serialised = json.dumps(message)
            await self._redis.execute("LPUSH", self._k(f"pubsub:{channel}"), serialised)
            await self._redis.execute("EXPIRE", self._k(f"pubsub:{channel}"), "3600")
        except Exception as exc:
            logger.error(f"Publish failed: {exc}")

    async def subscribe(self, channel, handler):
        if not self._redis.available:
            return
        try:
            if channel not in self.pubsub_handlers:
                self.pubsub_handlers[channel] = set()
                self._subscribed_channels.add(channel)
            self.pubsub_handlers[channel].add(handler)
            if self._pubsub_task is None or self._pubsub_task.done():
                self._pubsub_task = asyncio.create_task(self._pubsub_listener())
        except Exception as exc:
            logger.error(f"Subscribe failed: {exc}")

    def unsubscribe(self, channel, handler=None):
        if handler:
            self.pubsub_handlers.get(channel, set()).discard(handler)
        else:
            self.pubsub_handlers.pop(channel, None)
            self._subscribed_channels.discard(channel)

    async def _pubsub_listener(self):
        """Polling-based pub/sub listener for Upstash REST."""
        while self._redis.available and self.pubsub_handlers:
            try:
                for channel in list(self._subscribed_channels):
                    key = self._k(f"pubsub:{channel}")
                    while True:
                        raw = await self._redis.execute("RPOP", key)
                        if not raw:
                            break
                        try:
                            message = json.loads(raw)
                            for handler in self.pubsub_handlers.get(channel, set()):
                                try:
                                    if asyncio.iscoroutinefunction(handler):
                                        await handler(message)
                                    else:
                                        handler(message)
                                except Exception as exc:
                                    logger.error(f"Pub/sub handler error: {exc}")
                        except (json.JSONDecodeError, TypeError) as exc:
                            logger.error(f"Pub/sub parse error: {exc}")
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error(f"Pub/Sub listener error: {exc}")
            await asyncio.sleep(0.5)
        self._pubsub_task = None

    # -- cache --------------------------------------------------------------

    async def cache_get(self, key):
        async def _do():
            raw = await self._redis.execute("GET", self._k(f"cache:{key}"))
            return json.loads(raw) if raw else None

        return await self._safe(_do, None)

    def cache_get_sync(self, key):
        return self._run_async(self.cache_get(key))

    async def cache_set(self, key, val, ttl=None):
        ttl = ttl or int(getattr(config, "REDIS_CACHE_TTL", 300))
        serialised = json.dumps(val)
        await self._safe(lambda: self._redis.execute("SET", self._k(f"cache:{key}"), serialised, "EX", str(ttl)))

    def cache_set_sync(self, key, val, ttl=None):
        return self._run_async(self.cache_set(key, val, ttl))

    async def cache_delete(self, key):
        await self._safe(lambda: self._redis.execute("DEL", self._k(f"cache:{key}")))

    def cache_delete_sync(self, key):
        return self._run_async(self.cache_delete(key))

    async def cache_invalidate_pattern(self, pattern):
        async def _do():
            deleted = 0
            cursor = "0"
            full_pattern = self._k(f"cache:{pattern}")
            while True:
                result = await self._redis.execute("SCAN", cursor, "MATCH", full_pattern, "COUNT", "100")
                if not result or not isinstance(result, list) or len(result) < 2:
                    break
                cursor = result[0]
                keys = result[1]
                if keys:
                    await self._redis.execute("DEL", *keys)
                    deleted += len(keys)
                if cursor == "0":
                    break
            return deleted

        return await self._safe(_do, 0)

    def cache_invalidate_pattern_sync(self, pattern):
        return self._run_async(self.cache_invalidate_pattern(pattern))

    async def cache_get_or_set(self, key, factory, ttl=None):
        cached = await self.cache_get(key)
        if cached is not None:
            return cached
        lock_key = self._k(f"cache_lock:{key}")

        async def _lock():
            return await self._redis.execute("SET", lock_key, "1", "EX", "10", "NX")

        got = await self._safe(_lock, False)
        if got:
            try:
                value = await factory() if asyncio.iscoroutinefunction(factory) else factory()
                await self.cache_set(key, value, ttl)
                return value
            finally:
                await self._safe(lambda: self._redis.execute("DEL", lock_key))
        else:
            await asyncio.sleep(0.1)
            return await self.cache_get(key)

    # -- notification queue -------------------------------------------------

    async def enqueue_notification(self, nid, data, ttl=None):
        ttl = ttl or int(getattr(config, "REDIS_NOTIFICATION_QUEUE_TTL", 3600))
        serialised = json.dumps({"id": nid, "data": data})

        async def _do():
            await self._redis.execute_pipeline([
                ("LPUSH", self._k("notification:queue"), serialised),
                ("EXPIRE", self._k("notification:queue"), str(ttl)),
            ])

        await self._safe(_do)

    async def dequeue_notification(self):
        async def _do():
            raw = await self._redis.execute("RPOP", self._k("notification:queue"))
            return json.loads(raw) if raw else None

        return await self._safe(_do, None)

    async def get_notification_queue_size(self):
        async def _do():
            result = await self._redis.execute("LLEN", self._k("notification:queue"))
            return int(result) if result else 0

        return await self._safe(_do, 0)

    # -- upload progress ----------------------------------------------------

    async def set_upload_progress(self, uid, prog, ttl=300):
        await self._safe(lambda: self._redis.execute("SET", self._k(f"upload:{uid}:progress"), str(prog), "EX", str(ttl)))

    async def get_upload_progress(self, uid):
        async def _do():
            result = await self._redis.execute("GET", self._k(f"upload:{uid}:progress"))
            return float(result) if result else 0

        return await self._safe(_do, 0)

    async def delete_upload_progress(self, uid):
        await self._safe(lambda: self._redis.execute("DEL", self._k(f"upload:{uid}:progress")))


redis_service = RedisService()