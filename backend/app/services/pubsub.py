from __future__ import annotations
import asyncio, json, time
from typing import Any, Callable, Dict, List, Optional, Set
from app.core.redis import get_redis
from app.config import config
from app.logger import logger

class PubSubService:
    def __init__(self):
        self._redis = get_redis()
        self._handlers = {}
        self._polling = False
        self._poll_task = None
        self._pi = 0.5
    async def publish(self, channel, message):
        if not self._redis.available: return False
        try:
            s = json.dumps(message)
            await self._redis.execute("LPUSH", self._redis._k(f"pubsub:{channel}"), s)
            await self._redis.execute("EXPIRE", self._redis._k(f"pubsub:{channel}"), "3600")
            return True
        except Exception as e:
            logger.error(f"PubSub publish: {e}")
            return False
    async def subscribe(self, channel, handler):
        if not self._redis.available: return
        try:
            if channel not in self._handlers: self._handlers[channel] = set()
            self._handlers[channel].add(handler)
            if not self._polling:
                self._polling = True
                self._poll_task = asyncio.create_task(self._poll_loop())
        except Exception as e:
            logger.error(f"Subscribe: {e}")
    def unsubscribe(self, channel, handler=None):
        if handler: self._handlers.get(channel, set()).discard(handler)
        else: self._handlers.pop(channel, None)
        if not self._handlers:
            self._polling = False
            if self._poll_task and not self._poll_task.done(): self._poll_task.cancel()
    async def _poll_loop(self):
        while self._polling and self._redis.available and self._handlers:
            try:
                for ch in list(self._handlers.keys()):
                    key = self._redis._k(f"pubsub:{ch}")
                    while True:
                        raw = await self._redis.execute("RPOP", key)
                        if not raw: break
                        try:
                            msg = json.loads(raw)
                            for h in self._handlers.get(ch, set()):
                                try:
                                    if asyncio.iscoroutinefunction(h): await h(msg)
                                    else: h(msg)
                                except Exception as e: logger.error(f"PubSub handler: {e}")
                        except Exception as e: logger.error(f"PubSub parse: {e}")
            except asyncio.CancelledError: break
            except Exception as e: logger.error(f"PubSub poll: {e}")
            await asyncio.sleep(self._pi)
        self._poll_task = None
    async def publish_notification_created(self, uid, n): await self.publish("notification.created", {"userId": uid, "notification": n})
    async def publish_notification_read(self, uid, nid): await self.publish("notification.read", {"userId": uid, "notificationId": nid})
    async def publish_message_received(self, cid, msg): await self.publish("message.received", {"conversationId": cid, "message": msg})
    async def publish_presence_update(self, uid, online): await self.publish("presence.update", {"userId": uid, "isOnline": online})
    async def publish_typing_update(self, cid, uid, typing): await self.publish("typing.update", {"conversationId": cid, "userId": uid, "isTyping": typing})
    async def enqueue_notification(self, nid, data, ttl=None):
        ttl = ttl or int(getattr(config, "REDIS_NOTIFICATION_QUEUE_TTL", 3600))
        s = json.dumps({"id": nid, "data": data})
        await self._redis.execute_pipeline([("LPUSH", self._redis._k("notification:queue"), s), ("EXPIRE", self._redis._k("notification:queue"), str(ttl))])
    async def dequeue_notification(self):
        raw = await self._redis.execute("RPOP", self._redis._k("notification:queue"))
        if not raw: return None
        try: return json.loads(raw)
        except: return None
    async def get_notification_queue_size(self):
        r = await self._redis.execute("LLEN", self._redis._k("notification:queue"))
        return int(r) if r else 0
    async def stop(self):
        self._polling = False
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
            try: await self._poll_task
            except asyncio.CancelledError: pass
        self._poll_task = None

pubsub_service = PubSubService()
