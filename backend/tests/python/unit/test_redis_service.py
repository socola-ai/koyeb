import asyncio
import importlib.util
import os
import sys
import types


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "koyeb"))
MODULE_PATH = os.path.join(ROOT, "app", "services", "redis_service.py")


config_module = types.ModuleType("app.config")
config_module.config = types.SimpleNamespace(
    REDIS_URL="redis://localhost:6379",
    REDIS_HOST="localhost",
    REDIS_PORT=6379,
    REDIS_PASSWORD="",
    REDIS_TIMEOUT=5,
    REDIS_HEALTH_INTERVAL=30,
    REDIS_MAX_CONNECTIONS=10,
    REDIS_MAX_RETRIES=3,
    REDIS_KEY_PREFIX="mingle:",
    REDIS_PRESENCE_TTL=120,
    REDIS_TYPING_TTL=5,
    REDIS_SESSION_TTL=86400,
    REDIS_CACHE_TTL=300,
    REDIS_NOTIFICATION_QUEUE_TTL=3600,
    REDIS_RATE_LIMIT_MAX=100,
    REDIS_RATE_LIMIT_WINDOW=60,
)
logger_module = types.ModuleType("app.logger")
logger_module.logger = types.SimpleNamespace(info=lambda *args, **kwargs: None, warning=lambda *args, **kwargs: None, error=lambda *args, **kwargs: None)

app_module = types.ModuleType("app")
app_module.__path__ = [ROOT]
previous_app = sys.modules.get("app")
previous_config = sys.modules.get("app.config")
previous_logger = sys.modules.get("app.logger")
sys.modules.setdefault("app", app_module)
sys.modules["app.config"] = config_module
sys.modules["app.logger"] = logger_module

spec = importlib.util.spec_from_file_location("redis_service_under_test", MODULE_PATH)
redis_service_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(redis_service_module)
RedisService = redis_service_module.RedisService

if previous_app is None:
    sys.modules.pop("app", None)
else:
    sys.modules["app"] = previous_app
if previous_config is None:
    sys.modules.pop("app.config", None)
else:
    sys.modules["app.config"] = previous_config
if previous_logger is None:
    sys.modules.pop("app.logger", None)
else:
    sys.modules["app.logger"] = previous_logger


def test_build_kwargs_enables_ssl_for_upstash_urls(monkeypatch):
    monkeypatch.setattr(config_module.config, "REDIS_URL", "rediss://:password@host:6380")
    monkeypatch.setattr(config_module.config, "REDIS_TIMEOUT", 3)
    monkeypatch.setattr(config_module.config, "REDIS_HEALTH_INTERVAL", 15)

    service = RedisService.__new__(RedisService)
    service._prefix = "mingle:"

    kwargs = service._build_kwargs()

    assert kwargs["url"] == "rediss://:password@host:6380"
    assert kwargs["ssl"] is True
    assert kwargs["socket_timeout"] == 3
    assert kwargs["socket_connect_timeout"] == 3
    assert kwargs["health_check_interval"] == 15


def test_connect_method_returns_false_when_redis_unavailable(monkeypatch):
    service = RedisService.__new__(RedisService)
    service.client = None
    service.publisher = None
    service.subscriber = None
    service.connected = False

    assert asyncio.run(service.connect()) is False
