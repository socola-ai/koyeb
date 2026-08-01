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

_db_url = getattr(config, "ASYNC_DATABASE_URL", "") or "sqlite+aiosqlite:///../database/backend-prisma/dev.db"
connect_args = {}
if _db_url.startswith("postgresql+asyncpg://"):
    connect_args = {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
    if "?ssl=" not in _db_url:
        _db_url += (chr(38) + "ssl=require" if "?" in _db_url else "?ssl=require")

engine_options = {'echo': False, 'connect_args': connect_args}
if not _db_url.startswith('sqlite+'):
    engine_options.update({
        'pool_size': config.DB_POOL_SIZE,
        'max_overflow': config.DB_MAX_OVERFLOW,
        'pool_recycle': config.DB_POOL_RECYCLE,
        'pool_pre_ping': config.DB_POOL_PRE_PING,
        'pool_timeout': 30,
    })
engine = create_async_engine(_db_url, **engine_options)

AsyncSessionLocal = async_scoped_session(sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False), scopefunc=current_task)

Base = declarative_base()

class DBCompat:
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

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins=[origin.strip() for origin in config.ALLOWED_ORIGINS.split(',') if origin.strip()], ping_interval=config.SOCKET_IO_PING_INTERVAL / 1000, ping_timeout=config.SOCKET_IO_PING_TIMEOUT / 1000)
socket_app = socketio.ASGIApp(sio)

limiter = Limiter(key_func=get_remote_address, default_limits=["100 per minute"])

async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

async def get_sync_db():
    session = AsyncSessionLocal()
    try:
        yield session
    finally:
        await session.close()
