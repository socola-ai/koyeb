import os
from dotenv import load_dotenv

load_dotenv()


def _parse_window_seconds(value, default=60):
    if isinstance(value, int):
        return value
    if not value:
        return default
    value = str(value).strip()
    if value.isdigit():
        return int(value)
    if value.endswith("s"):
        return int(value[:-1])
    if value.endswith("m"):
        return int(value[:-1]) * 60
    if value.endswith("h"):
        return int(value[:-1]) * 3600
    return default


def _async_database_url(value):
    if value.startswith('postgresql://'):
        return value.replace('postgresql://', 'postgresql+asyncpg://', 1)
    if value.startswith('file:'):
        return 'sqlite+aiosqlite:///../neon-postgresql/backend-prisma/dev.db'
    if value.startswith('sqlite:///'):
        return value.replace('sqlite:///', 'sqlite+aiosqlite:///', 1)
    return value


class Config:
    """Application configuration."""

    NODE_ENV = os.getenv('NODE_ENV', 'development')
    PORT = int(os.getenv('PORT', '3000'))
    HOST = os.getenv('HOST', '0.0.0.0')
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'info')
    CORS_ORIGIN = os.getenv('CORS_ORIGIN', 'http://localhost:3001')
    CLIENT_URL = os.getenv('CLIENT_URL', 'http://localhost:3001')
    DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///../neon-postgresql/backend-prisma/dev.db')
    ASYNC_DATABASE_URL = os.getenv('ASYNC_DATABASE_URL', _async_database_url(DATABASE_URL))
    DB_POOL_SIZE = int(os.getenv('DB_POOL_SIZE', '5'))
    DB_MAX_OVERFLOW = int(os.getenv('DB_MAX_OVERFLOW', '10'))
    DB_POOL_RECYCLE = int(os.getenv('DB_POOL_RECYCLE', '1800'))
    DB_POOL_PRE_PING = os.getenv('DB_POOL_PRE_PING', 'true').lower() in ('1', 'true', 'yes')

    # Upstash Redis REST API (the only supported Redis backend)
    UPSTASH_REDIS_REST_URL = os.getenv('UPSTASH_REDIS_REST_URL', '')
    UPSTASH_REDIS_REST_TOKEN = os.getenv('UPSTASH_REDIS_REST_TOKEN', '')

    # Legacy Redis config (kept for TTL/prefix settings, NOT for connections)
    REDIS_URL = os.getenv('REDIS_URL', '')
    REDIS_HOST = os.getenv('REDIS_HOST', '')
    REDIS_PORT = int(os.getenv('REDIS_PORT', '6379'))
    REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', '')
    REDIS_TIMEOUT = int(os.getenv('REDIS_TIMEOUT', '5'))
    REDIS_MAX_RETRIES = int(os.getenv('REDIS_MAX_RETRIES', '3'))
    REDIS_HEALTH_INTERVAL = int(os.getenv('REDIS_HEALTH_INTERVAL', '30'))
    REDIS_MAX_CONNECTIONS = int(os.getenv('REDIS_MAX_CONNECTIONS', '10'))
    REDIS_KEY_PREFIX = os.getenv('REDIS_KEY_PREFIX', 'mingle:')
    REDIS_PRESENCE_TTL = int(os.getenv('REDIS_PRESENCE_TTL', '120'))
    REDIS_TYPING_TTL = int(os.getenv('REDIS_TYPING_TTL', '5'))
    REDIS_SESSION_TTL = int(os.getenv('REDIS_SESSION_TTL', '86400'))
    REDIS_CACHE_TTL = int(os.getenv('REDIS_CACHE_TTL', '300'))
    REDIS_NOTIFICATION_QUEUE_TTL = int(os.getenv('REDIS_NOTIFICATION_QUEUE_TTL', '3600'))
    REDIS_RATE_LIMIT_MAX = int(os.getenv('REDIS_RATE_LIMIT_MAX', os.getenv('RATE_LIMIT_MAX', '100')))
    REDIS_RATE_LIMIT_WINDOW = _parse_window_seconds(os.getenv('REDIS_RATE_LIMIT_WINDOW', os.getenv('RATE_LIMIT_WINDOW', '1m')))

    JWT_SECRET = os.getenv('JWT_SECRET', 'your-super-secret-jwt-key-change-in-production-min-32-chars')
    JWT_REFRESH_SECRET = os.getenv('JWT_REFRESH_SECRET', 'your-super-secret-refresh-jwt-key-change-in-production-min-32-chars')
    JWT_ACCESS_EXPIRES_IN = os.getenv('JWT_ACCESS_EXPIRES_IN', '15m')
    JWT_REFRESH_EXPIRES_IN = os.getenv('JWT_REFRESH_EXPIRES_IN', '30d')
    JWT_ALGORITHM = os.getenv('JWT_ALGORITHM', 'HS256').upper()
    JWT_ISSUER = os.getenv('JWT_ISSUER', 'chat-platform')
    JWT_AUDIENCE = os.getenv('JWT_AUDIENCE', 'chat-platform-client')
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv('ACCESS_TOKEN_EXPIRE_MINUTES', '15'))
    REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv('REFRESH_TOKEN_EXPIRE_DAYS', '30'))
    SESSION_EXPIRE_DAYS = int(os.getenv('SESSION_EXPIRE_DAYS', '30'))
    COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'false').lower() in ('1', 'true', 'yes')
    COOKIE_DOMAIN = os.getenv('COOKIE_DOMAIN', '')
    ALLOWED_ORIGINS = os.getenv('ALLOWED_ORIGINS', 'http://localhost:3001')

    GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')
    GOOGLE_CLIENT_SECRET = os.getenv('GOOGLE_CLIENT_SECRET', '')
    GOOGLE_OAUTH_REDIRECT_URL = os.getenv('GOOGLE_OAUTH_REDIRECT_URL', 'http://localhost:3001/auth/callback')
    GOOGLE_REDIRECT_URI = os.getenv('GOOGLE_REDIRECT_URI', GOOGLE_OAUTH_REDIRECT_URL)
    GOOGLE_ISSUER = os.getenv('GOOGLE_ISSUER', 'https://accounts.google.com')
    GOOGLE_ALLOWED_DOMAINS = [domain.strip() for domain in os.getenv('GOOGLE_ALLOWED_DOMAINS', '').split(',') if domain.strip()]
    SOCKET_IO_PATH = os.getenv('SOCKET_IO_PATH', '/socket.io')
    SOCKET_IO_PING_INTERVAL = int(os.getenv('SOCKET_IO_PING_INTERVAL', '25000'))
    SOCKET_IO_PING_TIMEOUT = int(os.getenv('SOCKET_IO_PING_TIMEOUT', '20000'))

    # Storage Provider: 'sanity' (default, round-robin) or 'local'
    STORAGE_PROVIDER = os.getenv('STORAGE_PROVIDER', 'sanity')

    # Cloudinary (fallback after all Sanity instances are exhausted)
    CLOUDINARY_CLOUD_NAME = os.getenv('CLOUDINARY_CLOUD_NAME', '')
    CLOUDINARY_API_KEY = os.getenv('CLOUDINARY_API_KEY', '')
    CLOUDINARY_API_SECRET = os.getenv('CLOUDINARY_API_SECRET', '')

    # Sanity Media Storage (up to 14 instances, round-robin with auto-failover)
    # .env format: SANITY_PROJECT_ID1, SANITY_API_TOKEN1, SANITY_DATASET1, etc.
    SANITY_INSTANCES = []
    for i in range(1, 15):
        pid = os.getenv(f'SANITY_PROJECT_ID{i}', '')
        if pid:
            SANITY_INSTANCES.append({
                'index': i,
                'project_id': pid,
                'token': os.getenv(f'SANITY_API_TOKEN{i}', ''),
                'dataset': os.getenv(f'SANITY_DATASET{i}', 'production'),
            })
    SANITY_BACKUP_DIR = os.getenv('SANITY_BACKUP_DIR', 'backups/sanity')

    @property
    def is_production(self):
        return self.NODE_ENV == 'production'

    @property
    def is_development(self):
        return self.NODE_ENV == 'development'

    @property
    def is_test(self):
        return self.NODE_ENV == 'test'

    @property
    def SQLALCHEMY_DATABASE_URI(self):
        url = self.DATABASE_URL
        if url.startswith('file:'):
            db_path = url.replace('file:', '').replace('./', '')
            return f'sqlite:///{os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "prisma", db_path)}'
        return url

    @property
    def SQLALCHEMY_TRACK_MODIFICATIONS(self):
        return False


config = Config()

__all__ = ["Config", "config"]