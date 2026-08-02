import asyncio, json, os, sys
from unittest.mock import AsyncMock, MagicMock
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'koyeb'))

@pytest.fixture
def no_redis_env():
    old_url = os.environ.pop('UPSTASH_REDIS_REST_URL', None)
    old_token = os.environ.pop('UPSTASH_REDIS_REST_TOKEN', None)
    yield
    if old_url: os.environ['UPSTASH_REDIS_REST_URL'] = old_url
    if old_token: os.environ['UPSTASH_REDIS_REST_TOKEN'] = old_token

@pytest.fixture
def with_redis_env():
    os.environ['UPSTASH_REDIS_REST_URL'] = 'https://test.upstash.io'
    os.environ['UPSTASH_REDIS_REST_TOKEN'] = 'test-token'
    yield
    os.environ.pop('UPSTASH_REDIS_REST_URL', None)
    os.environ.pop('UPSTASH_REDIS_REST_TOKEN', None)

class TestRedisUnavailable:
    def test_client_not_available(self, no_redis_env):
        if 'app.core' in sys.modules: del sys.modules['app.core']
        from app.core.redis import UpstashRedisClient
        UpstashRedisClient._instance = None
        client = UpstashRedisClient()
        assert client.available is False

    @pytest.mark.asyncio
    async def test_execute_returns_none(self, no_redis_env):
        if 'app.core' in sys.modules: del sys.modules['app.core']
        from app.core.redis import UpstashRedisClient
        UpstashRedisClient._instance = None
        client = UpstashRedisClient()
        result = await client.execute('PING')
        assert result is None

class TestRedisAvailable:
    @pytest.mark.asyncio
    async def test_execute_ping(self, with_redis_env):
        if 'app.core' in sys.modules: del sys.modules['app.core']
        from app.core.redis import UpstashRedisClient
        UpstashRedisClient._instance = None
        client = UpstashRedisClient()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'result': 'PONG'}
        mock_http = AsyncMock()
        mock_http.is_closed = False
        mock_http.post = AsyncMock(return_value=mock_response)
        client._http = mock_http
        result = await client.execute('PING')
        assert result == 'PONG'

class TestRedisServiceUnavailable:
    @pytest.mark.asyncio
    async def test_service_graceful_degradation(self, no_redis_env):
        if 'app.core' in sys.modules: del sys.modules['app.core']
        if 'app.services.redis_service' in sys.modules: del sys.modules['app.services.redis_service']
        from app.core.redis import UpstashRedisClient
        UpstashRedisClient._instance = None
        from app.services.redis_service import RedisService
        svc = RedisService()
        assert await svc.is_user_online('user1') is False
        assert await svc.get_online_users() == []
        assert await svc.get_user_id_by_socket('socket1') is None
        result = await svc.check_rate_limit('test')
        assert result['allowed'] is True

class TestRetryLogic:
    @pytest.mark.asyncio
    async def test_retry_on_timeout(self, with_redis_env):
        if 'app.core' in sys.modules: del sys.modules['app.core']
        from app.core.redis import UpstashRedisClient
        UpstashRedisClient._instance = None
        client = UpstashRedisClient()
        client._max_retries = 3
        import httpx
        success_resp = MagicMock()
        success_resp.status_code = 200
        success_resp.json.return_value = {'result': 'PONG'}
        mock_http = AsyncMock()
        mock_http.is_closed = False
        mock_http.post = AsyncMock(side_effect=[httpx.TimeoutException('timeout'), httpx.TimeoutException('timeout'), success_resp])
        client._http = mock_http
        result = await client.execute('PING')
        assert result == 'PONG'
