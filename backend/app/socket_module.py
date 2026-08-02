from app.extensions import sio, AsyncSessionLocal
from app.services.jwt_service import jwt_service
from app.services.redis_service import redis_service
from app.errors import UnauthorizedError
from app.logger import logger
from app.models import User
from sqlalchemy import select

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
                    logger.warning(f"Socket connect rejected: no token (sid={sid})")
                    return False
                # Verify JWT - will raise on expired/invalid
                try:
                    decoded = jwt_service.verify_access_token(token)
                except UnauthorizedError as e:
                    logger.warning(f"Socket connect rejected: {e.message} (sid={sid})")
                    return False
                user_id = decoded.get("userId")
                if not user_id:
                    return False
                # Check user is active (with Redis cache)
                cached_user = redis_service.cache_get_sync(f'user:{user_id}')
                if cached_user:
                    if not cached_user.get('is_active', True):
                        return False
                else:
                    # Async DB query — User.query is NOT available in async mode
                    async with AsyncSessionLocal() as session:
                        result = await session.execute(select(User).where(User.id == user_id))
                        user = result.scalar_one_or_none()
                        if not user or not getattr(user, "is_active", True):
                            return False
                        # Cache for future requests
                        redis_service.cache_set_sync(f'user:{user_id}', {
                            "id": user.id, "email": user.email, "username": user.username,
                            "role": getattr(user, "role", "USER") or "USER",
                            "is_active": getattr(user, "is_active", True),
                        }, 300)
                await redis_service.set_user_online(user_id, sid)
                logger.info(f"Socket connected: user={user_id}, sid={sid}")
            except Exception as exc:
                logger.error(f"Socket connect failed: {exc}")
                return False

        @self.io.on("disconnect")
        async def disconnect(sid):
            uid = await redis_service.get_user_id_by_socket(sid)
            if uid:
                await redis_service.set_user_offline(uid, sid)

        @self.io.on("send_message")
        async def send_message(sid, data):
            try:
                cid = data.get("conversationId", "")
                user_id = await redis_service.get_user_id_by_socket(sid)
                if not user_id:
                    return
                result = {
                    "conversationId": cid,
                    "senderId": user_id,
                    "content": data.get("content", ""),
                    "type": data.get("type", "TEXT"),
                    "createdAt": __import__("datetime").datetime.utcnow().isoformat() + "Z",
                    "id": data.get("clientMessageId", __import__("uuid").uuid4().hex),
                }
                await self.io.emit("receive_message", result)
            except Exception as e:
                logger.error("Socket send_message failed: " + str(e))

        @self.io.on("typing")
        async def typing(sid, data):
            cid = data.get("conversationId")
            user_id = await redis_service.get_user_id_by_socket(sid)
            if cid and user_id:
                await redis_service.set_typing(cid, user_id)
                await self.io.emit("typing", {"conversationId": cid, "userId": user_id})

        @self.io.on("stop_typing")
        async def stop_typing(sid, data):
            cid = data.get("conversationId")
            user_id = await redis_service.get_user_id_by_socket(sid)
            if cid and user_id:
                await redis_service.clear_typing(cid, user_id)
                await self.io.emit("stop_typing", {"conversationId": cid, "userId": user_id})

    def get_io(self):
        return self.io

    def restore_state(self):
        pass


socket_module = SocketModule()