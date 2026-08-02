import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.config import config
from app.logger import logger
from app.services.storage.base import StorageError, StorageProviderError, StorageQuotaExceeded, validate_file, build_result
from app.services.storage.providers import BaseStorageAdapter, CloudStorageAdapter, CloudinaryStorageAdapter, LocalStorageAdapter, SanityStorageAdapter


class QuotaManager:
    def __init__(self):
        self._usage: Dict[str, int] = {}

    def can_accept(self, provider: str, provider_account_id: Optional[str], size_bytes: int) -> bool:
        return True

    def record_upload(self, provider: str, provider_account_id: Optional[str], size_bytes: int) -> None:
        key = f'{provider}:{provider_account_id or "default"}'
        self._usage[key] = self._usage.get(key, 0) + size_bytes


class StorageManager:
    def __init__(self):
        self.quota_manager = QuotaManager()
        self._manifest_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'storage', 'fastapi-uploads', 'storage_manifest.json')
        self._manifest: Dict[str, Dict[str, Any]] = {}
        self._load_manifest()
        self._adapters: List[BaseStorageAdapter] = []
        self._build_adapters()

    def _build_adapters(self) -> None:
        """Build the storage adapter chain: Sanity (1-14) → Cloudinary → Local."""
        self._adapters = []
        # 1. All configured Sanity instances (round-robin, auto-failover)
        for instance in getattr(config, 'SANITY_INSTANCES', []) or []:
            self._adapters.append(SanityStorageAdapter(instance))
        # 2. Cloudinary fallback (after all Sanity instances are exhausted)
        cloudinary_adapter = CloudinaryStorageAdapter()
        if cloudinary_adapter.is_configured:
            self._adapters.append(cloudinary_adapter)
        # 3. Local storage (last resort fallback)
        self._adapters.append(LocalStorageAdapter())

    def _load_manifest(self) -> None:
        try:
            if os.path.exists(self._manifest_path):
                with open(self._manifest_path, 'r', encoding='utf-8') as handle:
                    loaded = json.load(handle)
                self._manifest = loaded if isinstance(loaded, dict) else {}
            else:
                self._manifest = {}
        except Exception as exc:
            logger.warning('Unable to load storage manifest: %s', exc)
            self._manifest = {}

    def _save_manifest(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._manifest_path), exist_ok=True)
            with open(self._manifest_path, 'w', encoding='utf-8') as handle:
                json.dump(self._manifest, handle, indent=2)
        except Exception as exc:
            logger.warning('Unable to save storage manifest: %s', exc)

    def _record_manifest(self, asset_id: str, result: Dict[str, Any]) -> None:
        self._manifest[asset_id] = {
            'asset_id': asset_id,
            'provider': result.get('provider', 'local'),
            'provider_account_id': result.get('providerAccountId'),
            'provider_asset_id': result.get('providerAssetId'),
            'url': result.get('url'),
            'filename': result.get('filename'),
            'mime_type': result.get('mimeType'),
            'file_size': result.get('fileSize'),
            'checksum': result.get('checksum'),
            'uploaded_at': datetime.utcnow().isoformat(),
        }
        self._save_manifest()

    def upload_bytes(self, file_bytes: bytes, mime_type: Optional[str], filename: Optional[str], provider: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        validation = validate_file(file_bytes, mime_type, filename)
        if not validation.get('success'):
            return validation
        safe_name = validation.get('filename')
        if provider and provider.lower() != 'auto':
            adapters = [self._adapter_for_name(provider)] if self._adapter_for_name(provider) else []
        else:
            adapters = self._adapters
        last_error: Optional[str] = None
        for adapter in adapters:
            if not adapter:
                continue
            try:
                if not self.quota_manager.can_accept(adapter.name, getattr(adapter, 'instance', {}).get('index') if hasattr(adapter, 'instance') else None, len(file_bytes)):
                    raise StorageQuotaExceeded('Quota exceeded for storage provider')
                result = adapter.upload_bytes(file_bytes, mime_type, safe_name, metadata)
                if result.get('success'):
                    self.quota_manager.record_upload(result.get('provider', 'local'), result.get('providerAccountId'), result.get('fileSize', len(file_bytes)))
                    self._record_manifest(result['assetId'], result)
                    return result
            except (StorageProviderError, StorageQuotaExceeded, StorageError) as exc:
                last_error = str(exc)
                logger.warning('Storage provider %s failed: %s', adapter.name, exc)
        fallback_result = LocalStorageAdapter().upload_bytes(file_bytes, mime_type, safe_name, metadata)
        if fallback_result.get('success'):
            self.quota_manager.record_upload(fallback_result.get('provider', 'local'), fallback_result.get('providerAccountId'), fallback_result.get('fileSize', len(file_bytes)))
            self._record_manifest(fallback_result['assetId'], fallback_result)
            return fallback_result
        return build_result(False, error=last_error or 'Upload failed')

    def _adapter_for_name(self, provider: str) -> Optional[BaseStorageAdapter]:
        provider = (provider or '').lower()
        if provider == 'sanity':
            for adapter in self._adapters:
                if adapter.name == 'sanity':
                    return adapter
            return None
        if provider == 'cloudinary':
            for adapter in self._adapters:
                if adapter.name == 'cloudinary':
                    return adapter
            return None
        if provider == 'cloud':
            for adapter in self._adapters:
                if adapter.name == 'cloud':
                    return adapter
            return None
        if provider == 'local':
            for adapter in self._adapters:
                if adapter.name == 'local':
                    return adapter
            return None
        return None

    def delete_asset(self, asset_id: str) -> Dict[str, Any]:
        entry = self._manifest.get(asset_id)
        if not entry:
            return build_result(False, error='File not found in manifest')
        provider = str(entry.get('provider') or 'local').lower()
        adapter = None
        if provider == 'sanity':
            instance_index = entry.get('provider_account_id')
            instance = None
            for inst in getattr(config, 'SANITY_INSTANCES', []) or []:
                if inst.get('index') == instance_index:
                    instance = inst
                    break
            if not instance:
                return build_result(False, error=f'Sanity instance {instance_index} is no longer configured')
            adapter = SanityStorageAdapter(instance)
        elif provider == 'cloudinary':
            adapter = CloudinaryStorageAdapter()
        elif provider == 'cloud':
            adapter = CloudStorageAdapter()
        else:
            adapter = LocalStorageAdapter()
        try:
            result = adapter.delete_asset(asset_id)
            if result.get('success'):
                self._manifest.pop(asset_id, None)
                self._save_manifest()
                return build_result(True, deleted=True)
            return result
        except Exception as exc:
            return build_result(False, error=str(exc))

    def backup_all(self) -> Dict[str, Any]:
        backup_path = os.path.join(os.path.dirname(self._manifest_path), f'manifest_backup_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.json')
        try:
            with open(backup_path, 'w', encoding='utf-8') as handle:
                json.dump(self._manifest, handle, indent=2)
            return build_result(True, backup_file=backup_path, file_count=len(self._manifest))
        except Exception as exc:
            return build_result(False, error=str(exc))

    def restore_from_backup(self, backup_file: Optional[str] = None) -> Dict[str, Any]:
        backup_dir = os.path.dirname(self._manifest_path)
        if backup_file is None:
            backups = [name for name in os.listdir(backup_dir) if name.startswith('manifest_backup_')]
            if not backups:
                return build_result(False, error='No backup files found')
            backup_file = os.path.join(backup_dir, sorted(backups)[-1])
        backup_path = os.path.abspath(backup_file)
        if os.path.commonpath([backup_dir, backup_path]) != os.path.abspath(backup_dir):
            return build_result(False, error='Backup file must be inside the backup directory')
        try:
            with open(backup_path, 'r', encoding='utf-8') as handle:
                restored = json.load(handle)
            self._manifest = restored if isinstance(restored, dict) else {}
            self._save_manifest()
            return build_result(True, restored_count=len(self._manifest), backup_file=backup_path)
        except Exception as exc:
            return build_result(False, error=str(exc))

    def list_files(self) -> Dict[str, Any]:
        return build_result(True, files=list(self._manifest.values()), count=len(self._manifest))

    def get_stats(self) -> Dict[str, Any]:
        total_size = sum(int(entry.get('file_size') or 0) for entry in self._manifest.values())
        by_provider: Dict[str, int] = {}
        for entry in self._manifest.values():
            provider = entry.get('provider', 'unknown')
            by_provider[provider] = by_provider.get(provider, 0) + 1
        return build_result(True, total_files=len(self._manifest), total_bytes=total_size, distribution=by_provider)


storage_manager = StorageManager()