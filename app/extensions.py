"""
Application extensions — async SQLAlchemy (asyncpg) + Upstash Redis REST + Socket.IO.

All database operations use async SQLAlchemy with asyncpg for Neon PostgreSQL.
Redis uses Upstash REST API via httpx (no redis-py needed).
Socket.IO runs in async ASGI mode.

Optimized for Railway deployment with connection pooling and graceful handling.
"""
import os
from sqlalchemy import (Column, String, Text, Boolean, DateTime, Integer, ForeignKey, UniqueConstraint, Index, or_, and_, text)
from sqlalchemy.orm import sessionmaker, declarative_base, relationship, backref
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_scoped_session
from asyncio import current_task
from slowapi import Limiter
from slowapi.util import get_remote_address
import socketio
from app.config import config
from app.logger import logger

# ============================================================
# Async Database Engine (Neon PostgreSQL via asyncpg)
# ============================================================
_db_url = getattr(config, "ASYNC_DATABASE_URL", "")

# Fallback to SQLite only in development when no DATABASE_URL is set
if not _db_url:
    if config.is_production:
        logger.error("CRITICAL: No DATABASE_URL set in production! App will not function correctly.")
    else:
        _db_url = "sqlite+aiosqlite:///../database/backend-prisma/dev.db"
        logger.warning("No DATABASE_URL set — falling back to local SQLite (development only)")

connect_args = {}
if _db_url.startswith("postgresql+asyncpg://"):
    # Neon/PgBouncer requires these settings to avoid prepared statement issues
    connect_args = {
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
    }
    # Ensure SSL is set for Neon PostgreSQL
    if "?ssl=" not in _db_url and "sslmode=" not in _db_url:
        _db_url += ("&ssl=require" if "?" in _db_url else "?ssl=require")
    logger.info("Using Neon PostgreSQL with asyncpg (SSL enabled)")

engine_options = {'echo': False, 'connect_args': connect_args}
# Only use connection pooling for PostgreSQL (not SQLite)
if not _db_url.startswith('sqlite+'):
    engine_options.update({
        'pool_size': config.DB_POOL_SIZE,
        'max_overflow': config.DB_MAX_OVERFLOW,
        'pool_recycle': config.DB_POOL_RECYCLE,
        'pool_pre_ping': config.DB_POOL_PRE_PING,
        'pool_timeout': 30,
    })
    logger.info(f"Database pool: size={config.DB_POOL_SIZE}, overflow={config.DB_MAX_OVERFLOW}, recycle={config.DB_POOL_RECYCLE}s")

engine = create_async_engine(_db_url, **engine_options)

AsyncSessionLocal = async_scoped_session(
    sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False),
    scopefunc=current_task,
)

Base = declarative_base()


class DBCompat:
    """Compatibility wrapper so existing models.py keeps working with db.Column etc."""
    Column = staticmethod(Column)
    String = staticmethod(String)
    Text = staticmethod(Text)
    Boolean = staticmethod(Boolean)
    DateTime = staticmethod(DateTime)
    Integer = staticmethod(Integer)
    ForeignKey = staticmethod(ForeignKey)
    UniqueConstraint = staticmethod(UniqueConstraint)
    Index = staticmethod(Index)
    relationship = staticmethod(relationship)
    backref = staticmethod(backref)
    or_ = staticmethod(or_)
    and_ = staticmethod(and_)
    text = staticmethod(text)
    Model = Base

    @property
    def session(self):
        return AsyncSessionLocal()

    async def create_all(self):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def dispose(self):
        await engine.dispose()


db = DBCompat()

# ============================================================
# Socket.IO (async ASGI) — configured for production
# ============================================================
_cors_origins = [origin.strip() for origin in config.ALLOWED_ORIGINS.split(',') if origin.strip()]
if not _cors_origins:
    _cors_origins = ["*"]  # Fallback — should be set via env in production

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins=_cors_origins,
    ping_interval=config.SOCKET_IO_PING_INTERVAL / 1000,
    ping_timeout=config.SOCKET_IO_PING_TIMEOUT / 1000,
    # Railway uses a reverse proxy — these settings ensure stable WebSocket
    cors_credentials=True,
)
socket_app = socketio.ASGIApp(sio)

# ============================================================
# Rate Limiter
# ============================================================
limiter = Limiter(key_func=get_remote_address, default_limits=["100 per minute"])


# ============================================================
# Async DB Dependency
# ============================================================
async def get_db():
    """FastAPI dependency that yields an async session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def get_sync_db():
    """Compatibility: returns a session-like object with sync query interface."""
    session = AsyncSessionLocal()
    try:
        yield session
    finally:
        await session.close()