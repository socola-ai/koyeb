import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'koyeb')))

from app.services.storage_manager import storage_manager


def test_storage_manager_uses_fallback_for_missing_provider():
    result = storage_manager.upload_bytes(
        b'hello world',
        'text/plain',
        'hello.txt',
        provider='missing',
    )
    assert result['success'] is True
    assert result['url']
    assert result['assetId']
