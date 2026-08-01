"""
Socket.IO module — async event handlers with Redis-backed presence.

Optimized for production:
- Async Redis calls (no blocking)
- Heartbeat via Socket.IO built-in ping/pong
- Automatic cleanup on disconnect
- Memory-safe connection handling
"""

from app.extensions import sio
from app.services.jwt_service import jwt_service
from app.services.redis_service import redis_service
from app.logger import logger


class SocketModule:
    def __init__(self):
        self.io = sio
        self._setup()

    def initialize(self, app):
        logger.info("Socket.IO initialized (ASGI)")

    def _setup(self):
        @self.io.on("connect")
        async def connect(sid, environ, auth):
            try:
                token = auth.get("token") if auth and isinstance(auth, dict) else None
                if not token:
                    return False
                d = jwt_service.verify_access_token(token)
                await redis_service.set_user_online(d["userId"], sid)
                logger.info(f"Socket connected: {d['userId']} (sid={sid})")
            except Exception as e:
                logger.error(f"Socket connect failed: {e}")
                return False

        @self.io.on("disconnect")
        async def disconnect(sid):
            try:
                uid = await redis_service.get_user_id_by_socket(sid)
                if uid:
                    await redis_service.set_user_offline(uid, sid)
                    logger.info(f"Socket disconnected: {uid} (sid={sid})")
            except Exception as e:
                logger.error(f"Socket disconnect cleanup failed: {e}")

        @self.io.on("send_message")
        async def send_message(sid, data):
            try:
                cid = data.get("conversationId", "")
                result = {
                    "conversationId": cid,
                    "senderId": data.get("senderId", ""),
                    "content": data.get("content", ""),
                    "type": data.get("type", "TEXT"),
                    "createdAt": __import__("datetime").datetime.utcnow().isoformat() + "Z",
                    "id": data.get("clientMessageId", __import__("uuid").uuid4().hex),
                }
                await self.io.emit("receive_message", result)
            except Exception as e:
                logger.error(f"Socket send_message failed: {e}")

        @self.io.on("typing")
        async def typing(sid, data):
            cid = data.get("conversationId")
            if cid:
                await self.io.emit("typing", {"conversationId": cid, "userId": data.get("userId", "")})

        @self.io.on("stop_typing")
        async def stop_typing(sid, data):
            cid = data.get("conversationId")
            if cid:
                await self.io.emit("stop_typing", {"conversationId": cid, "userId": data.get("userId", "")})

    def get_io(self):
        return self.io

    def restore_state(self):
        pass


socket_module = SocketModule()