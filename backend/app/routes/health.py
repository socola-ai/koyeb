from fastapi import APIRouter
from datetime import datetime
from app.extensions import engine
from app.services.redis_service import redis_service
from app.socket_module import socket_module
from sqlalchemy import text
import os

router = APIRouter()


@router.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}


@router.get("/ready")
async def ready():
    db_ok = False
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            db_ok = result.scalar() == 1
    except Exception:
        pass
    redis_ok = await redis_service.check_health()
    return {"status": "ready" if (db_ok and redis_ok) else "not_ready", "services": {"database": db_ok, "redis": redis_ok, "socket": socket_module.get_io() is not None}}


@router.get("/metrics")
async def metrics():
    return {"pid": os.getpid(), "redis": {"connected": redis_service.is_connected()}}
