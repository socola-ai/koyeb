import os
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

import httpx

from app.config import config
from app.logger import logger
from app.services.storage.base import StorageError, StorageProviderError, _safe_filename, build_public_url, build_result, compute_checksum


class BaseStorageAdapter:
    name = 'base'

    def upload_bytes(self, file_bytes: bytes, mime_type: Optional[str], filename: Optional[str], metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        raise NotImplementedError

    def delete_asset(self, asset_id: str) -> Dict[str, Any]:
        raise NotImplementedError

    def describe(self) -> Dict[str, Any]:
        return {'name': self.name}


class LocalStorageAdapter(BaseStorageAdapter):
    name = 'local'

    def __init__(self, base_dir: Optional[str] = None, public_prefix: Optional[str] = None):
        self.base_dir = base_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'storage', 'fastapi-uploads')
        self.public_prefix = public_prefix or '/uploads'

    def upload_bytes(self, file_bytes: bytes, mime_type: Optional[str], filename: Optional[str], metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        safe_name = _safe_filename(filename)
        os.makedirs(self.base_dir, exist_ok=True)
        year_month = datetime.utcnow().strftime('%Y-%m')
        sub_dir = os.path.join(self.base_dir, year_month)
        os.makedirs(sub_dir, exist_ok=True)
        file_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}-{safe_name}"
        path = os.path.join(sub_dir, file_name)
        with open(path, 'wb') as handle:
            handle.write(file_bytes)
        public_path = f"{self.public_prefix}/{year_month}/{file_name}"
        asset_id = f"local-{uuid.uuid4().hex}"
        logger.info('Stored file locally: %s', asset_id)
        return build_result(
            True,
            url=build_public_url(public_path),
            assetId=asset_id,
            provider='local',
            providerAccountId='local',
            providerAssetId=asset_id,
            filename=safe_name,
            mimeType=mime_type or 'application/octet-stream',
            fileSize=len(file_bytes),
            checksum=compute_checksum(file_bytes),
        )

    def delete_asset(self, asset_id: str) -> Dict[str, Any]:
        return build_result(False, error='Local delete is not supported for this asset')


class SanityStorageAdapter(BaseStorageAdapter):
    name = 'sanity'

    def __init__(self, instance: Dict[str, Any]):
        self.instance = instance

    def _build_cdn_url(self, asset_id: str, asset_type: str) -> str:
        project_id = self.instance.get('project_id')
        dataset = self.instance.get('dataset', 'production')
        if asset_type == 'images':
            rest = asset_id.replace('image-', '', 1)
            return f"https://cdn.sanity.io/images/{project_id}/{dataset}/{rest}"
        rest = asset_id.replace('file-', '', 1)
        return f"https://cdn.sanity.io/files/{project_id}/{dataset}/{rest}"

    def upload_bytes(self, file_bytes: bytes, mime_type: Optional[str], filename: Optional[str], metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self.instance.get('token') or not self.instance.get('project_id'):
            raise StorageProviderError('Sanity instance is not configured')
        safe_name = _safe_filename(filename)
        asset_type = 'images' if mime_type and mime_type.startswith('image/') else 'files'
        url = f"https://{self.instance['project_id']}.api.sanity.io/v2021-06-07/assets/{self.instance.get('dataset', 'production')}/{asset_type}"
        headers = {
            'Authorization': f"Bearer {self.instance['token']}",
            'Content-Type': mime_type or 'application/octet-stream',
        }
        # Retry logic for transient failures
        last_error = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=120) as client:
                    response = client.post(url, headers=headers, content=file_bytes, params={'filename': safe_name})
                if response.status_code in (200, 201):
                    data = response.json()
                    asset_id = data.get('_id')
                    if not asset_id:
                        raise StorageProviderError('Sanity did not return an asset id')
                    return build_result(
                        True,
                        url=self._build_cdn_url(asset_id, asset_type),
                        assetId=asset_id,
                        provider='sanity',
                        providerAccountId=self.instance.get('index'),
                        providerAssetId=asset_id,
                        filename=safe_name,
                        mimeType=mime_type or 'application/octet-stream',
                        fileSize=len(file_bytes),
                        checksum=compute_checksum(file_bytes),
                    )
                elif response.status_code == 413:
                    # File too large for this Sanity instance — treat as quota exceeded
                    raise StorageProviderError(f'Sanity upload rejected (413): file too large for instance {self.instance.get("index")}')
                elif response.status_code >= 500:
                    last_error = f'Sanity server error: {response.status_code}'
                    logger.warning('Sanity upload attempt %d failed: %s', attempt + 1, last_error)
                    continue
                else:
                    # 4xx errors (except 413) — check if it's a quota/storage limit
                    body_text = response.text[:500].lower()
                    if any(kw in body_text for kw in ['quota', 'limit', 'storage', 'exceeded', 'full', 'capacity']):
                        raise StorageProviderError(f'Sanity instance {self.instance.get("index")} storage limit reached: {response.status_code}')
                    raise StorageProviderError(f'Sanity upload failed: {response.status_code}')
            except StorageProviderError:
                raise
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_error = str(exc)
                logger.warning('Sanity upload attempt %d network error: %s', attempt + 1, exc)
                continue
            except Exception as exc:
                last_error = str(exc)
                logger.error('Sanity upload error: %s', exc)
                raise StorageProviderError(f'Sanity upload failed: {exc}')
        raise StorageProviderError(f'Sanity upload failed after retries: {last_error}')

    def delete_asset(self, asset_id: str) -> Dict[str, Any]:
        if not self.instance.get('token') or not self.instance.get('project_id'):
            raise StorageProviderError('Sanity instance is not configured')
        url = f"https://{self.instance['project_id']}.api.sanity.io/v2021-06-07/assets/{self.instance.get('dataset', 'production')}/{asset_id}"
        headers = {'Authorization': f"Bearer {self.instance['token']}"}
        with httpx.Client(timeout=30) as client:
            response = client.delete(url, headers=headers)
        if response.status_code in (200, 204, 404):
            return build_result(True, deleted=True)
        raise StorageProviderError(f'Sanity delete failed: {response.status_code}')


class CloudinaryStorageAdapter(BaseStorageAdapter):
    """Cloudinary storage adapter — used as fallback after all Sanity instances are exhausted."""
    name = 'cloudinary'

    def __init__(self):
        self.cloud_name = os.getenv('CLOUDINARY_CLOUD_NAME', '')
        self.api_key = os.getenv('CLOUDINARY_API_KEY', '')
        self.api_secret = os.getenv('CLOUDINARY_API_SECRET', '')
        self._configured = bool(self.cloud_name and self.api_key and self.api_secret)

    @property
    def is_configured(self) -> bool:
        return self._configured

    def upload_bytes(self, file_bytes: bytes, mime_type: Optional[str], filename: Optional[str], metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self._configured:
            raise StorageProviderError('Cloudinary is not configured — missing CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, or CLOUDINARY_API_SECRET')
        safe_name = _safe_filename(filename)
        # Use Cloudinary upload API with unsigned upload (or signed with API key)
        import base64
        import hashlib
        import time

        # Generate a unique public_id
        public_id = f"mingle_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}"

        # Build upload parameters
        timestamp = str(int(time.time()))
        params = {
            'file': f'data:{mime_type or "application/octet-stream"};base64,{base64.b64encode(file_bytes).decode()}',
            'public_id': public_id,
            'timestamp': timestamp,
            'resource_type': 'auto',
        }

        # Generate signature
        signature_base = '&'.join(f'{k}={v}' for k, v in sorted(params.items()) if k != 'file')
        signature_base += self.api_secret
        signature = hashlib.sha1(signature_base.encode()).hexdigest()

        params['api_key'] = self.api_key
        params['signature'] = signature

        upload_url = f'https://api.cloudinary.com/v1_1/{self.cloud_name}/auto/upload'

        # Retry logic
        last_error = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=120) as client:
                    response = client.post(upload_url, data=params)
                if response.status_code in (200, 201):
                    data = response.json()
                    asset_id = data.get('public_id', public_id)
                    url = data.get('secure_url', data.get('url', ''))
                    return build_result(
                        True,
                        url=url,
                        assetId=asset_id,
                        provider='cloudinary',
                        providerAccountId='cloudinary',
                        providerAssetId=asset_id,
                        filename=safe_name,
                        mimeType=mime_type or 'application/octet-stream',
                        fileSize=len(file_bytes),
                        checksum=compute_checksum(file_bytes),
                    )
                elif response.status_code >= 500:
                    last_error = f'Cloudinary server error: {response.status_code}'
                    logger.warning('Cloudinary upload attempt %d failed: %s', attempt + 1, last_error)
                    continue
                else:
                    raise StorageProviderError(f'Cloudinary upload failed: {response.status_code} - {response.text[:300]}')
            except StorageProviderError:
                raise
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_error = str(exc)
                logger.warning('Cloudinary upload attempt %d network error: %s', attempt + 1, exc)
                continue
            except Exception as exc:
                last_error = str(exc)
                logger.error('Cloudinary upload error: %s', exc)
                raise StorageProviderError(f'Cloudinary upload failed: {exc}')
        raise StorageProviderError(f'Cloudinary upload failed after retries: {last_error}')

    def delete_asset(self, asset_id: str) -> Dict[str, Any]:
        if not self._configured:
            raise StorageProviderError('Cloudinary is not configured')
        import hashlib
        import time

        timestamp = str(int(time.time()))
        signature_base = f'public_id={asset_id}&timestamp={timestamp}{self.api_secret}'
        signature = hashlib.sha1(signature_base.encode()).hexdigest()

        delete_url = f'https://api.cloudinary.com/v1_1/{self.cloud_name}/resources/delete'
        params = {
            'public_id': asset_id,
            'timestamp': timestamp,
            'api_key': self.api_key,
            'signature': signature,
        }

        try:
            with httpx.Client(timeout=30) as client:
                response = client.post(delete_url, data=params)
            if response.status_code in (200, 202, 404):
                return build_result(True, deleted=True)
            raise StorageProviderError(f'Cloudinary delete failed: {response.status_code}')
        except StorageProviderError:
            raise
        except Exception as exc:
            raise StorageProviderError(f'Cloudinary delete failed: {exc}')


class CloudStorageAdapter(BaseStorageAdapter):
    name = 'cloud'

    def __init__(self, fallback_adapter: Optional[BaseStorageAdapter] = None):
        self.fallback_adapter = fallback_adapter or LocalStorageAdapter()

    def upload_bytes(self, file_bytes: bytes, mime_type: Optional[str], filename: Optional[str], metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.fallback_adapter.upload_bytes(file_bytes, mime_type, filename, metadata)

    def delete_asset(self, asset_id: str) -> Dict[str, Any]:
        return self.fallback_adapter.delete_asset(asset_id)