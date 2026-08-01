"""Async Redis service optimized for Upstash Redis."""
import asyncio
import json
import time
from datetime import datetime

from app.config import config
from app.logger import logger

try:
    import redis.asyncio as aioredis
    REDIS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised when redis is unavailable
    aioredis = None
    REDIS_AVAILABLE = False


class RedisService:
    def __init__(self):
        self.client = None
        self.publisher = None
        self.subscriber = None
        self.pubsub = None
        self.connected = False
        self.pubsub_handlers = {}
        self._subscribed_channels = set()
        self._pubsub_task = None
        self._prefix = getattr(config, "REDIS_KEY_PREFIX", "mingle:")
        self._connect()

    def _k(self, key):
        return f"{self._prefix}{key}"

    def _build_kwargs(self):
        if config.REDIS_URL:
            kw = {"url": config.REDIS_URL, "decode_responses": True}
        else:
            kw = {"host": config.REDIS_HOST or "localhost", "port": config.REDIS_PORT, "decode_responses": True}
            if config.REDIS_PASSWORD:
                kw["password"] = config.REDIS_PASSWORD

        kw["socket_timeout"] = getattr(config, "REDIS_TIMEOUT", 5)
        kw["socket_connect_timeout"] = getattr(config, "REDIS_TIMEOUT", 5)
        kw["retry_on_timeout"] = True
        kw["health_check_interval"] = getattr(config, "REDIS_HEALTH_INTERVAL", 30)
        kw["max_connections"] = getattr(config, "REDIS_MAX_CONNECTIONS", 10)

        if config.REDIS_URL and config.REDIS_URL.startswith("rediss://"):
            kw["ssl"] = True

        return kw

    def _connect(self):
        if not REDIS_AVAILABLE or aioredis is None:
            return
        try:
            kw = self._build_kwargs()
            if config.REDIS_URL:
                kw.pop('url', None)
                self.client = aioredis.from_url(config.REDIS_URL, **kw)
            else:
                self.client = aioredis.Redis(**kw)
            self.publisher = self.client
            self.subscriber = self.client
            self.connected = True
            logger.info("[OK] Redis initialized for Upstash")
        except Exception as exc:  # pragma: no cover - connection bootstrap
            self.connected = False
            logger.error(f"Redis init failed: {exc}")

    async def connect(self):
        if self.client is None or self.publisher is None or self.subscriber is None:
            self._connect()
        if not self.connected or self.client is None:
            return False

        max_retries = getattr(config, "REDIS_MAX_RETRIES", 3)
        for attempt in range(max_retries):
            try:
                await self.client.ping()
                self.connected = True
                return True
            except Exception as exc:
                self.connected = False
                logger.warning(f"Redis ping {attempt + 1}/{max_retries} failed: {exc}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(min(2, attempt + 1))
        return False

    async def disconnect(self):
        try:
            if self.pubsub is not None:
                await self.pubsub.close()
        except Exception as exc:
            logger.warning(f"Redis pubsub close failed: {exc}")
        finally:
            self.pubsub = None

        for client in (self.client, self.publisher, self.subscriber):
            if client is None:
                continue
            try:
                await client.aclose()
            except Exception as exc:
                logger.warning(f"Redis client close failed: {exc}")

        self.client = None
        self.publisher = None
        self.subscriber = None
        self.connected = False
        self._subscribed_channels.clear()
        self.pubsub_handlers.clear()
        self._pubsub_task = None

    def is_connected(self):
        return self.connected

    async def check_health(self):
        if not self.connected or self.client is None:
            return False
        try:
            return await self.client.ping() is True
        except Exception as exc:
            logger.warning(f"Redis health check failed: {exc}")
            self.connected = False
            return False

    def _run_async(self, coro):
        try:
            return asyncio.run(coro)
        except RuntimeError:
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(coro)
            finally:
                loop.close()

    async def _safe(self, fn, fb=None):
        if self.client is None:
            await self.connect()
            if not self.connected or self.client is None:
                return fb
        try:
            return await fn()
        except Exception as exc:
            logger.error(f"Redis op failed: {exc}")
            self.connected = False
            await self.connect()
            return fb

    async def set_user_online(self, uid, sid):
        ttl = getattr(config, "REDIS_PRESENCE_TTL", 120)

        async def _do():
            p = self.client.pipeline()
            p.sadd(self._k("online:users"), str(uid))
            p.sadd(self._k(f"user:{uid}:sockets"), str(sid))
            p.set(self._k(f"socket:{sid}:user"), str(uid), ex=ttl)
            p.hset(self._k(f"user:{uid}:status"), mapping={"isOnline": "true", "lastSeen": datetime.utcnow().isoformat()})
            p.expire(self._k(f"user:{uid}:status"), ttl)
            await p.execute()

        await self._safe(_do)

    async def set_user_offline(self, uid, sid):
        async def _do():
            p = self.client.pipeline()
            p.srem(self._k(f"user:{uid}:sockets"), str(sid))
            p.delete(self._k(f"socket:{sid}:user"))
            await p.execute()

            socket_count = await self.client.scard(self._k(f"user:{uid}:sockets"))
            if socket_count == 0:
                await self.client.srem(self._k("online:users"), str(uid))
                await self.client.delete(self._k(f"user:{uid}:sockets"))
                await self.client.hset(self._k(f"user:{uid}:status"), mapping={"isOnline": "false", "lastSeen": datetime.utcnow().isoformat()})
                await self.client.expire(self._k(f"user:{uid}:status"), 3600)

        await self._safe(_do)

    async def refresh_presence(self, uid, sid):
        ttl = getattr(config, "REDIS_PRESENCE_TTL", 120)

        async def _do():
            p = self.client.pipeline()
            p.expire(self._k(f"socket:{sid}:user"), ttl)
            p.expire(self._k(f"user:{uid}:status"), ttl)
            await p.execute()

        await self._safe(_do)

    async def is_user_online(self, uid):
        async def _do():
            return await self.client.sismember(self._k("online:users"), str(uid))

        return await self._safe(_do, False)

    async def get_online_users(self):
        async def _do():
            return list(await self.client.smembers(self._k("online:users")))

        return await self._safe(_do, [])

    async def get_user_sockets(self, uid):
        async def _do():
            return list(await self.client.smembers(self._k(f"user:{uid}:sockets")))

        return await self._safe(_do, [])

    async def get_user_id_by_socket(self, sid):
        async def _do():
            return await self.client.get(self._k(f"socket:{sid}:user"))

        return await self._safe(_do, None)

    async def get_user_status(self, uid):
        if not self.connected or self.client is None:
            return {"isOnline": False, "lastSeen": datetime.utcnow()}
        try:
            status = await self.client.hgetall(self._k(f"user:{uid}:status"))
            return {"isOnline": status.get("isOnline") == "true", "lastSeen": datetime.fromisoformat(status["lastSeen"]) if status.get("lastSeen") else datetime.utcnow()}
        except Exception:
            return {"isOnline": False, "lastSeen": datetime.utcnow()}

    async def set_session(self, sid, data, ttl=None):
        ttl = ttl or getattr(config, "REDIS_SESSION_TTL", 86400)
        await self._safe(lambda: self.client.set(self._k(f"session:{sid}"), json.dumps(data), ex=ttl))

    def set_session_sync(self, sid, data, ttl=None):
        return self._run_async(self.set_session(sid, data, ttl))

    async def get_session(self, sid):
        async def _do():
            value = await self.client.get(self._k(f"session:{sid}"))
            return json.loads(value) if value else None

        return await self._safe(_do, None)

    async def delete_session(self, sid):
        await self._safe(lambda: self.client.delete(self._k(f"session:{sid}")))

    def delete_session_sync(self, sid):
        return self._run_async(self.delete_session(sid))

    async def check_rate_limit(self, key, limit=None, window=None):
        limit = limit or getattr(config, "REDIS_RATE_LIMIT_MAX", 100)
        window = window or getattr(config, "REDIS_RATE_LIMIT_WINDOW", 60)
        if not self.connected or self.client is None:
            return {"allowed": True, "remaining": limit, "resetAt": 0}
        try:
            rk = self._k(f"ratelimit:{key}")
            p = self.client.pipeline()
            p.incr(rk)
            p.expire(rk, window)
            result = await p.execute()
            ttl = await self.client.ttl(rk)
            count = int(result[0]) if result else 0
            return {"allowed": count <= limit, "remaining": max(0, limit - count), "resetAt": int(time.time() * 1000) + max(0, ttl) * 1000}
        except Exception as exc:
            logger.error(f"Rate limit failed: {exc}")
            return {"allowed": True, "remaining": limit, "resetAt": 0}

    async def check_and_set_message_dedup(self, cid, ttl=60):
        async def _do():
            return await self.client.set(self._k(f"msg:dedup:{cid}"), "1", ex=ttl, nx=True) is not None

        return await self._safe(_do, True)

    async def set_typing(self, cid, uid, ttl=None):
        ttl = ttl or getattr(config, "REDIS_TYPING_TTL", 5)
        await self._safe(lambda: self.client.set(self._k(f"typing:{cid}:{uid}"), "1", ex=ttl))

    async def clear_typing(self, cid, uid):
        await self._safe(lambda: self.client.delete(self._k(f"typing:{cid}:{uid}")))

    async def get_typing_users(self, cid):
        async def _do():
            users = []
            async for key in self.client.scan_iter(match=self._k(f"typing:{cid}:*"), count=100):
                parts = key.split(":")
                if len(parts) >= 4:
                    users.append(parts[-1])
            return users

        return await self._safe(_do, [])

    async def set_unread_count(self, uid, cid, count):
        await self._safe(lambda: self.client.hset(self._k(f"unread:{uid}"), cid, str(count)))

    async def get_unread_count(self, uid, cid):
        async def _do():
            value = await self.client.hget(self._k(f"unread:{uid}"), cid)
            return int(value) if value else 0

        return await self._safe(_do, 0)

    async def get_all_unread_counts(self, uid):
        async def _do():
            counts = await self.client.hgetall(self._k(f"unread:{uid}"))
            return {key: int(value) for key, value in counts.items()}

        return await self._safe(_do, {})

    async def clear_unread_count(self, uid, cid):
        await self._safe(lambda: self.client.hdel(self._k(f"unread:{uid}"), cid))

    async def publish(self, ch, msg):
        if not self.connected or self.publisher is None:
            return
        try:
            await self.publisher.publish(self._k(f"pubsub:{ch}"), json.dumps(msg))
        except Exception as exc:
            logger.error(f"Publish failed: {exc}")

    async def subscribe(self, ch, handler):
        if not self.connected or self.subscriber is None:
            return
        try:
            if ch not in self.pubsub_handlers:
                self.pubsub_handlers[ch] = set()
                if self.pubsub is None:
                    self.pubsub = self.subscriber.pubsub()
                if ch not in self._subscribed_channels:
                    await self.pubsub.subscribe(self._k(f"pubsub:{ch}"))
                    self._subscribed_channels.add(ch)
                if self._pubsub_task is None or self._pubsub_task.done():
                    self._pubsub_task = asyncio.create_task(self._pubsub_listener())
            self.pubsub_handlers[ch].add(handler)
        except Exception as exc:
            logger.error(f"Subscribe failed: {exc}")

    def unsubscribe(self, ch, handler=None):
        if handler:
            self.pubsub_handlers.get(ch, set()).discard(handler)
        else:
            self.pubsub_handlers.pop(ch, None)
            self._subscribed_channels.discard(ch)

    async def _pubsub_listener(self):
        if not self.pubsub:
            return
        try:
            async for message in self.pubsub.listen():
                if message.get("type") != "message":
                    continue
                channel = message.get("channel")
                if not isinstance(channel, str):
                    channel = channel.decode("utf-8") if channel else ""
                log = channel.replace(self._prefix + "pubsub:", "") if isinstance(channel, str) else channel
                try:
                    parsed = json.loads(message.get("data"))
                    for handler in self.pubsub_handlers.get(log, set()):
                        try:
                            if asyncio.iscoroutinefunction(handler):
                                await handler(parsed)
                            else:
                                handler(parsed)
                        except Exception as exc:
                            logger.error(f"Pub/sub handler error: {exc}")
                except Exception as exc:
                    logger.error(f"Pub/sub parse error: {exc}")
        except Exception as exc:
            logger.error(f"Pub/Sub listener error: {exc}")
        finally:
            self._pubsub_task = None
            if self.connected:
                await asyncio.sleep(2)
                if self.connected:
                    self._pubsub_task = asyncio.create_task(self._pubsub_listener())

    async def cache_get(self, key):
        async def _do():
            value = await self.client.get(self._k(f"cache:{key}"))
            return json.loads(value) if value else None

        return await self._safe(_do, None)

    def cache_get_sync(self, key):
        return self._run_async(self.cache_get(key))

    async def cache_set(self, key, val, ttl=None):
        ttl = ttl or getattr(config, "REDIS_CACHE_TTL", 300)
        await self._safe(lambda: self.client.set(self._k(f"cache:{key}"), json.dumps(val), ex=ttl))

    def cache_set_sync(self, key, val, ttl=None):
        return self._run_async(self.cache_set(key, val, ttl))

    async def cache_delete(self, key):
        await self._safe(lambda: self.client.delete(self._k(f"cache:{key}")))

    def cache_delete_sync(self, key):
        return self._run_async(self.cache_delete(key))

    async def cache_invalidate_pattern(self, pat):
        async def _do():
            keys = []
            async for key in self.client.scan_iter(match=self._k(f"cache:{pat}"), count=100):
                keys.append(key)
            if keys:
                await self.client.delete(*keys)

        await self._safe(_do)

    def cache_invalidate_pattern_sync(self, pat):
        return self._run_async(self.cache_invalidate_pattern(pat))

    async def cache_get_or_set(self, key, factory, ttl=None):
        cached = await self.cache_get(key)
        if cached is not None:
            return cached
        lock_key = self._k(f"cache_lock:{key}")

        async def _lock():
            return await self.client.set(lock_key, "1", ex=10, nx=True)

        got = await self._safe(_lock, False)
        if got:
            try:
                value = await factory() if asyncio.iscoroutinefunction(factory) else factory()
                await self.cache_set(key, value, ttl)
                return value
            finally:
                await self._safe(lambda: self.client.delete(lock_key))
        else:
            await asyncio.sleep(0.1)
            return await self.cache_get(key)

    async def enqueue_notification(self, nid, data, ttl=None):
        ttl = ttl or getattr(config, "REDIS_NOTIFICATION_QUEUE_TTL", 3600)

        async def _do():
            p = self.client.pipeline()
            p.lpush(self._k("notification:queue"), json.dumps({"id": nid, "data": data}))
            p.expire(self._k("notification:queue"), ttl)
            await p.execute()

        await self._safe(_do)

    async def dequeue_notification(self):
        async def _do():
            value = await self.client.rpop(self._k("notification:queue"))
            return json.loads(value) if value else None

        return await self._safe(_do, None)

    async def get_notification_queue_size(self):
        async def _do():
            return await self.client.llen(self._k("notification:queue"))

        return await self._safe(_do, 0)

    async def set_upload_progress(self, uid, prog, ttl=300):
        await self._safe(lambda: self.client.set(self._k(f"upload:{uid}:progress"), str(prog), ex=ttl))

    async def get_upload_progress(self, uid):
        async def _do():
            value = await self.client.get(self._k(f"upload:{uid}:progress"))
            return float(value) if value else 0

        return await self._safe(_do, 0)

    async def delete_upload_progress(self, uid):
        await self._safe(lambda: self.client.delete(self._k(f"upload:{uid}:progress")))


redis_service = RedisService()
