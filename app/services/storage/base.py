import hashlib
import os
import re
from datetime import datetime
from typing import Any, Dict, Optional

from app.config import config
from app.logger import logger

MAX_FILE_SIZE_BYTES = 100 * 1024 * 1024
ALLOWED_MIME_PREFIXES = (
    'image/',
    'video/',
    'application/pdf',
    'application/zip',
    'application/x-rar-compressed',
    'application/x-7z-compressed',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.',
    'application/vnd.ms-excel',
    'application/vnd.ms-powerpoint',
    'text/plain',
    'application/octet-stream',
)


class StorageError(Exception):
    """Base class for storage failures."""


class StorageProviderError(StorageError):
    """Raised when a specific provider rejects an upload."""


class StorageQuotaExceeded(StorageError):
    """Raised when usage exceeds configured quota."""


def _safe_filename(filename: Optional[str]) -> str:
    if not filename:
        return 'file'
    base = os.path.basename(str(filename))
    base = re.sub(r'[^A-Za-z0-9._-]+', '-', base)
    base = base[:255]
    return base or 'file'


def validate_file(file_bytes: bytes, mime_type: Optional[str], filename: Optional[str]) -> Dict[str, Any]:
    if not file_bytes:
        return {'success': False, 'error': 'File is empty'}
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        return {'success': False, 'error': 'File exceeds the 100 MB limit'}
    if mime_type and mime_type != 'application/octet-stream':
        if not mime_type.startswith(ALLOWED_MIME_PREFIXES):
            return {'success': False, 'error': f'File type "{mime_type}" is not allowed'}
    return {'success': True, 'filename': _safe_filename(filename)}


def compute_checksum(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def build_result(success: bool, **data: Any) -> Dict[str, Any]:
    result = {'success': success}
    result.update(data)
    return result


def build_public_url(path: str) -> str:
    # In production (Koyeb), use the public CLIENT_URL or PUBLIC_URL env var
    public_url = os.getenv('PUBLIC_URL', '').strip().rstrip('/')
    if not public_url:
        public_url = str(getattr(config, 'CLIENT_URL', '')).strip().rstrip('/')
    if public_url:
        return f'{public_url}{path}'
    # Fallback for local development
    host = str(getattr(config, 'HOST', 'localhost'))
    port = str(getattr(config, 'PORT', '3000'))
    if host in {'0.0.0.0', '::'}:
        host = 'localhost'
    return f'http://{host}:{port}{path}'
