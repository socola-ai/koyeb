from app.extensions import sio
from app.services.jwt_service import jwt_service
from app.services.redis_service import redis_service
from app.logger import logger
from app.models import User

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
                if not token: return False
                decoded = jwt_service.verify_access_token(token)
                user = User.query.filter_by(id=decoded.get("userId")).first()
                if not user or not getattr(user, "is_active", True):
                    return False
                await redis_service.set_user_online(decoded["userId"], sid)
                logger.info("Connected: " + str(decoded["userId"]))
            except Exception as exc:
                logger.error("Socket connect failed: " + str(exc))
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