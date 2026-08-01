"""
Production-ready entry point for Railway deployment.
Supports Railway PORT, production HTTPS proxy headers, and graceful startup/shutdown.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn
from app import create_app
from app.config import config
from app.logger import logger

# Create the FastAPI app instance (Railway uses this for ASGI if needed)
app = create_app()


def bootstrap():
    """Start the server with production-ready uvicorn settings."""
    logger.info("Starting Chat Platform Backend (FastAPI)...")
    logger.info(f"Environment: NODE_ENV={config.NODE_ENV}, PORT={config.PORT}, HOST={config.HOST}")

    # Validate critical environment variables
    missing = []
    if not config.DATABASE_URL or config.DATABASE_URL.startswith('sqlite'):
        if config.is_production:
            missing.append("DATABASE_URL (Neon PostgreSQL)")
    if not config.UPSTASH_REDIS_REST_URL:
        logger.warning("UPSTASH_REDIS_REST_URL not set — Redis features will be unavailable")
    if not config.JWT_SECRET or 'change-me' in config.JWT_SECRET:
        if config.is_production:
            missing.append("JWT_SECRET (must be set to a secure value)")
    if not config.GOOGLE_CLIENT_ID:
        logger.warning("GOOGLE_CLIENT_ID not set — Google OAuth will not work")

    if missing:
        logger.error(f"CRITICAL: Missing required environment variables: {', '.join(missing)}")
        logger.error("Set these in your Railway dashboard before deploying.")
        # Don't crash — let the app start so healthcheck passes and you can debug

    # Production-ready uvicorn settings:
    # - proxy_headers: trust X-Forwarded-* headers from Railway's reverse proxy
    # - forwarded_allow_ips: trust all proxies (Railway uses internal proxy)
    # - access_log: disabled in production for performance
    uvicorn.run(
        app,
        host=config.HOST,
        port=config.PORT,
        proxy_headers=True,
        forwarded_allow_ips="*",
        access_log=not config.is_production,
        log_level=config.LOG_LEVEL,
        timeout_keep_alive=30,
        timeout_graceful_shutdown=10,
    )


if __name__ == "__main__":
    bootstrap()