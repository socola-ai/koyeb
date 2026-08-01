import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uvicorn
from app import create_app
from app.config import config
from app.logger import logger
from app.services.redis_service import redis_service
from app.services.jwt_service import jwt_service
from app.socket_module import socket_module

app = create_app()

def bootstrap():
    logger.info("Starting Chat Platform Backend (FastAPI)...")
    try: redis_service.connect()
    except: logger.warning("Redis unavailable")
    try: jwt_service.cleanup_expired_sessions()
    except: pass
    try: socket_module.restore_state()
    except: pass
    logger.info(f"Server started on http://{config.HOST}:{config.PORT}")
    uvicorn.run(app, host=config.HOST, port=config.PORT)

if __name__ == "__main__":
    bootstrap()
