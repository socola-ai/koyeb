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
        self.base_dir = base_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'storage', 'fastapi-uploads')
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
        with httpx.Client(timeout=120) as client:
            response = client.post(url, headers=headers, content=file_bytes, params={'filename': safe_name})
        if response.status_code not in (200, 201):
            raise StorageProviderError(f'Sanity upload failed: {response.status_code}')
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


class CloudStorageAdapter(BaseStorageAdapter):
    name = 'cloud'

    def __init__(self, fallback_adapter: Optional[BaseStorageAdapter] = None):
        self.fallback_adapter = fallback_adapter or LocalStorageAdapter()

    def upload_bytes(self, file_bytes: bytes, mime_type: Optional[str], filename: Optional[str], metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.fallback_adapter.upload_bytes(file_bytes, mime_type, filename, metadata)

    def delete_asset(self, asset_id: str) -> Dict[str, Any]:
        return self.fallback_adapter.delete_asset(asset_id)
