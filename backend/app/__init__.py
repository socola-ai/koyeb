"""
FastAPI application factory with lifespan events, security headers,
request ID middleware, and proper async startup/shutdown.

Serves both the API and the frontend static files (ALL-IN RAILWAY).
"""

import os
import uuid
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import config
from app.extensions import engine, Base, sio, socket_app, limiter, db
from app.logger import logger
from app.middleware.error_handler import app_error_handler, generic_exception_handler
from app.errors import AppError
from app.routes import (
    auth_router, users_router, friends_router, conversations_router,
    messages_router, notifications_router, uploads_router, health_router, files_router,
)
from app.api.health import router as redis_health_router
from app.api.storage_health import router as storage_health_router
from app.socket_module import socket_module
from app.services.redis_service import redis_service
from app.services.jwt_service import jwt_service
from slowapi.errors import RateLimitExceeded


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Chat Platform Backend (FastAPI) on Railway...")
    try:
        await db.create_all()
        logger.info("Database tables verified/created")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
    try:
        await redis_service.connect()
        logger.info("Redis connected")
    except Exception as e:
        logger.warning(f"Redis unavailable: {e}")
    try:
        await jwt_service.cleanup_expired_sessions()
    except Exception as e:
        logger.warning(f"Session cleanup failed: {e}")
    try:
        socket_module.restore_state()
    except Exception:
        pass
    logger.info(f"Server ready on {config.HOST}:{config.PORT}")
    yield
    logger.info("Shutting down gracefully...")
    try:
        await redis_service.disconnect()
    except Exception:
        pass
    try:
        await engine.dispose()
    except Exception:
        pass
    logger.info("Shutdown complete")


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get('X-Request-ID', str(uuid.uuid4()))
        request.state.request_id = request_id
        request.state.start_time = time.time()
        response = await call_next(request)
        response.headers['X-Request-ID'] = request_id
        response.headers['X-Process-Time'] = f'{(time.time() - request.state.start_time) * 1000:.2f}ms'
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        if config.is_production:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        return response


def create_app():
    app = FastAPI(
        title="Chat Platform API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if not config.is_production else None,
        redoc_url="/redoc" if not config.is_production else None,
    )
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGIN.split(",") if config.CORS_ORIGIN != "*" else ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.limiter = limiter
    app.add_exception_handler(
        RateLimitExceeded,
        lambda r, e: JSONResponse(
            status_code=429,
            content={"success": False, "error": {"code": "RATE_LIMIT", "message": "Rate limit exceeded"}},
        ),
    )
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # upload_dir = koyeb/app/storage/fastapi-uploads (local) or /app/app/storage/fastapi-uploads (Docker)
    upload_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "fastapi-uploads")
    os.makedirs(upload_dir, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=upload_dir), name="uploads")

    # ============================================================
    # API Routes
    # ============================================================
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(users_router, prefix="/api/users")
    app.include_router(friends_router, prefix="/api/friends")
    app.include_router(conversations_router, prefix="/api/conversations")
    app.include_router(messages_router, prefix="/api/messages")
    app.include_router(notifications_router, prefix="/api/notifications")
    app.include_router(uploads_router, prefix="/api/uploads")
    app.include_router(health_router, prefix="/api/health")
    app.include_router(files_router, prefix="/api/files")
    app.include_router(redis_health_router, prefix="/api")
    app.include_router(storage_health_router, prefix="/api")

    @app.get("/health")
    async def root_health():
        return {"status": "ok", "timestamp": time.time()}

    @app.get("/readiness")
    async def root_readiness():
        db_ok = False
        try:
            async with engine.connect() as conn:
                from sqlalchemy import text
                result = await conn.execute(text("SELECT 1"))
                db_ok = result.scalar() == 1
        except Exception:
            pass
        redis_ok = await redis_service.check_health()
        return {"status": "ready" if (db_ok and redis_ok) else "not_ready", "services": {"database": db_ok, "redis": redis_ok}}

    @app.get("/liveness")
    async def root_liveness():
        return {"status": "alive", "pid": os.getpid()}

    # ============================================================
    # WebSocket (Socket.IO)
    # ============================================================
    app.mount("/socket.io", socket_app)

    # ============================================================
    # Frontend Static Files (ALL-IN RAILWAY)
    # Serve the Vite-built frontend from frontend/dist
    # Resolves correctly for both Docker (/app/frontend/dist)
    # and local dev (d:\Chat platform\frontend\dist)
    # ============================================================
    _app_dir = os.path.dirname(os.path.abspath(__file__))          # .../app
    _backend_dir = os.path.dirname(_app_dir)                        # .../backend
    _repo_root = os.path.dirname(_backend_dir)                      # .../Chat platform
    _candidate_paths = [
        os.path.join(_backend_dir, "frontend", "dist"),  # Docker: /app/frontend/dist
        os.path.join(_repo_root, "frontend", "dist"),    # Local:  d:\Chat platform\frontend\dist
    ]
    frontend_dist = next((p for p in _candidate_paths if os.path.isdir(p)), _candidate_paths[0])
    if os.path.isdir(frontend_dist):
        # Serve static assets (CSS, JS, images)
        assets_dir = os.path.join(frontend_dist, "assets")
        if os.path.isdir(assets_dir):
            app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

        # SPA routing fallback — serve index.html for all non-API, non-socket routes
        @app.get("/{path:path}")
        async def spa_fallback(path: str):
            # Don't intercept API or socket.io routes
            if path.startswith("api/") or path.startswith("socket.io") or path.startswith("uploads/"):
                return JSONResponse(status_code=404, content={"success": False, "error": {"code": "NOT_FOUND", "message": "Not found"}})

            # Try to serve the exact file
            file_path = os.path.join(frontend_dist, path)
            if os.path.isfile(file_path):
                return FileResponse(file_path)

            # Try .html extension (clean URLs: /login -> /login.html)
            html_path = os.path.join(frontend_dist, f"{path}.html")
            if os.path.isfile(html_path):
                return FileResponse(html_path)

            # SPA fallback: return index.html for client-side routing
            index_path = os.path.join(frontend_dist, "index.html")
            if os.path.isfile(index_path):
                return FileResponse(index_path)

            return JSONResponse(status_code=404, content={"success": False, "error": {"code": "NOT_FOUND", "message": "Not found"}})

        logger.info(f"Frontend static files served from {frontend_dist}")
    else:
        logger.warning(f"Frontend dist not found at {frontend_dist} — frontend will not be served")

    logger.info("Chat Platform Backend (FastAPI) configured for Railway (ALL-IN)")
    return app