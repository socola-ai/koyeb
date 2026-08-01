import os
import json
import shutil
import httpx
import uuid as uuid_module
from datetime import datetime
from app.config import config
from app.logger import logger

# Local fallback storage when Sanity is unavailable
LOCAL_UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "storage", "fastapi-uploads")

# Max upload size: 100 MB (fastapi route) / 60 MB (sanity files asset)
MAX_FILE_SIZE_BYTES = 100 * 1024 * 1024
ALLOWED_MIME_PREFIXES = ('image/', 'video/', 'application/pdf', 'application/zip', 'application/x-rar-compressed', 'application/x-7z-compressed', 'application/msword', 'application/vnd.openxmlformats-officedocument.', 'application/vnd.ms-excel', 'application/vnd.ms-powerpoint', 'text/plain', 'application/octet-stream')

# Map sanity asset id suffix -> real CDN extension
_EXTENSION_MAP = {
    '-jpg': '.jpg',
    '-jpeg': '.jpeg',
    '-png': '.png',
    '-gif': '.gif',
    '-webp': '.webp',
    '-avif': '.avif',
    '-svg': '.svg',
    '-pdf': '.pdf',
    '-mp4': '.mp4',
    '-webm': '.webm',
}


def _build_cdn_url(project_id, dataset, asset_id, asset_type):
    """Build a CDN url from a sanity asset id."""
    if asset_type == 'images':
        rest = asset_id.replace('image-', '', 1)
        for suffix, ext in sorted(_EXTENSION_MAP.items(), key=lambda item: -len(item[0])):
            if rest.endswith(suffix):
                rest = rest[:-len(suffix)] + ext
                break
        return f"https://cdn.sanity.io/images/{project_id}/{dataset}/{rest}"
    rest = asset_id.replace('file-', '', 1)
    return f"https://cdn.sanity.io/files/{project_id}/{dataset}/{rest}"


def _safe_filename(filename):
    if not filename:
        return 'file'
    # Strip directory traversal and control chars, cap length
    base = os.path.basename(str(filename))
    base = ''.join(ch for ch in base if ch not in '\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0A\x0B\x0C\x0D\x0E\x0F')
    base = base[:255]
    return base or 'file'


class SanityService:
    """Sanity media storage service with round-robin across 10 instances."""

    def __init__(self):
        self.instances = config.SANITY_INSTANCES
        self.backup_dir = config.SANITY_BACKUP_DIR
        self._round_robin_idx = 0
        self._manifest_file = os.path.join(self.backup_dir, 'manifest.json')
        self._load_manifest()

    def _load_manifest(self):
        """Load the manifest tracking which file is on which instance."""
        try:
            if os.path.exists(self._manifest_file):
                with open(self._manifest_file, 'r') as f:
                    loaded = json.load(f)
                self._manifest = loaded if isinstance(loaded, dict) else {}
            else:
                self._manifest = {}
        except Exception:
            self._manifest = {}

    def _save_manifest(self):
        """Save the manifest."""
        os.makedirs(self.backup_dir, exist_ok=True)
        try:
            with open(self._manifest_file, 'w') as f:
                json.dump(self._manifest, f, indent=2)
        except Exception as e:
            logger.error(f'Failed to save manifest: {e}')

    def _peek_instance(self, offset):
        """Peek the instance `offset` slots ahead in the round-robin sequence."""
        if not self.instances:
            return None
        return self.instances[(self._round_robin_idx + offset) % len(self.instances)]

    def _get_next_instance(self):
        """Get the next Sanity instance using round-robin."""
        if not self.instances:
            return None
        instance = self.instances[self._round_robin_idx % len(self.instances)]
        self._round_robin_idx += 1
        return instance

    def _get_instance_by_index(self, index):
        """Get a Sanity instance by its index number."""
        for inst in self.instances:
            if inst['index'] == index:
                return inst
        return None

    def validate_file(self, file_bytes, mime_type, filename):
        """Validate size and mime type up front (400-level errors)."""
        if file_bytes is None or len(file_bytes) == 0:
            return {'success': False, 'error': 'File is empty'}
        if len(file_bytes) > MAX_FILE_SIZE_BYTES:
            return {'success': False, 'error': 'File exceeds the 100 MB limit'}
        if mime_type and mime_type != 'application/octet-stream':
            if not mime_type.startswith(ALLOWED_MIME_PREFIXES):
                return {'success': False, 'error': f'File type "{mime_type}" is not allowed'}
        return {'success': True}

    async def _upload_to_instance(self, instance, file_bytes, mime_type, filename):
        """Attempt a single upload. Returns dict or None on failure."""
        asset_type = 'images' if mime_type and mime_type.startswith('image/') else 'files'
        url = f"https://{instance['project_id']}.api.sanity.io/v2021-06-07/assets/{instance['dataset']}/{asset_type}"
        headers = {
            'Authorization': f"Bearer {instance['token']}",
            'Content-Type': mime_type or 'application/octet-stream',
        }

        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(url, headers=headers, content=file_bytes, params={'filename': filename}, timeout=120)
        if response.status_code not in (200, 201):
            logger.error(f'Sanity upload failed: {response.status_code} {response.text[:300]}')
            return None

        data = response.json()
        asset_id = data.get('_id', '')
        if not asset_id:
            logger.error('Sanity upload returned no asset id')
            return None

        cdn_url = _build_cdn_url(instance['project_id'], instance['dataset'], asset_id, asset_type)

        self._manifest[asset_id] = {
            'instance_index': instance['index'],
            'project_id': instance['project_id'],
            'dataset': instance['dataset'],
            'asset_id': asset_id,
            'cdn_url': cdn_url,
            'filename': filename,
            'mime_type': mime_type,
            'file_size': len(file_bytes),
            'uploaded_at': datetime.utcnow().isoformat(),
        }
        self._save_manifest()

        logger.info(f'File uploaded to Sanity instance {instance["index"]}: {filename} ({len(file_bytes)} bytes)')
        return {
            'success': True,
            'url': cdn_url,
            'assetId': asset_id,
            'instanceIndex': instance['index'],
            'filename': filename,
            'mimeType': mime_type,
            'fileSize': len(file_bytes),
        }

    async def upload_file(self, file_bytes, mime_type, filename):
        """Upload a file to Sanity using round-robin, failing over to the next instance."""
        if not self.instances:
            return {'success': False, 'error': 'No Sanity instances configured'}

        validation = self.validate_file(file_bytes, mime_type, filename)
        if not validation['success']:
            return validation

        safe_name = _safe_filename(filename)
        attempts = len(self.instances)
        last_error = None

        for offset in range(attempts):
            instance = self._peek_instance(offset)
            if not instance:
                break
            try:
                result = await self._upload_to_instance(instance, file_bytes, mime_type or 'application/octet-stream', safe_name)
                if result:
                    self._round_robin_idx += offset + 1
                    return result
            except Exception as e:
                last_error = str(e)
                logger.error(f'Sanity instance {instance["index"]} upload error: {e}')
            # instance failed -> fall through to next offset

        self._round_robin_idx += 1

        # Fallback: save locally if all Sanity instances failed
        logger.warning('All Sanity instances failed, falling back to local storage')
        return self._save_local(file_bytes, mime_type, safe_name)

    def _save_local(self, file_bytes, mime_type, filename):
        """Save file to local uploads directory as fallback."""
        try:
            os.makedirs(LOCAL_UPLOAD_DIR, exist_ok=True)
            year_month = datetime.utcnow().strftime('%Y-%m')
            sub_dir = os.path.join(LOCAL_UPLOAD_DIR, year_month)
            os.makedirs(sub_dir, exist_ok=True)

            # Generate unique filename
            ext = ''
            if filename and '.' in filename:
                ext = '.' + filename.rsplit('.', 1)[-1]
            unique_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{uuid_module.uuid4().hex[:8]}-{filename or 'file'}"

            file_path = os.path.join(sub_dir, unique_name)
            with open(file_path, 'wb') as f:
                f.write(file_bytes)

            # Build URL - use the backend host
            local_url = f"http://localhost:{config.PORT}/uploads/{year_month}/{unique_name}"

            logger.info(f'File saved locally: {unique_name} ({len(file_bytes)} bytes)')
            return {
                'success': True,
                'url': local_url,
                'assetId': f'local-{uuid_module.uuid4().hex}',
                'instanceIndex': 0,
                'filename': filename or 'file',
                'mimeType': mime_type or 'application/octet-stream',
                'fileSize': len(file_bytes),
            }
        except Exception as e:
            logger.error(f'Local save failed: {e}')
            return {'success': False, 'error': f'Upload failed: {str(e)}'}

    async def delete_file(self, asset_id):
        """Delete a file from its Sanity instance."""
        entry = self._manifest.get(asset_id)
        if not entry:
            return {'success': False, 'error': 'File not found in manifest'}

        instance = self._get_instance_by_index(entry['instance_index'])
        if not instance:
            return {'success': False, 'error': 'Sanity instance not found'}

        url = f"https://{instance['project_id']}.api.sanity.io/v2021-06-07/assets/{instance['dataset']}/{asset_id}"
        headers = {'Authorization': f"Bearer {instance['token']}"}

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.delete(url, headers=headers, timeout=30)
            # 404 means the asset is already gone -> treat as success cleanup
            if response.status_code in (200, 204, 404):
                del self._manifest[asset_id]
                self._save_manifest()
                logger.info(f'File deleted from Sanity: {asset_id}')
                return {'success': True}
            return {'success': False, 'error': f'Delete failed: {response.status_code}'}
        except Exception as e:
            logger.error(f'Sanity delete error: {e}')
            return {'success': False, 'error': str(e)}

    def backup_all(self):
        """Backup the manifest to the backup directory."""
        os.makedirs(self.backup_dir, exist_ok=True)
        backup_file = os.path.join(self.backup_dir, f'manifest_backup_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.json')
        try:
            with open(backup_file, 'w') as f:
                json.dump(self._manifest, f, indent=2)
            logger.info(f'Sanity manifest backed up to {backup_file}')
            return {'success': True, 'backup_file': backup_file, 'file_count': len(self._manifest)}
        except Exception as e:
            logger.error(f'Sanity backup error: {e}')
            return {'success': False, 'error': str(e)}

    def restore_from_backup(self, backup_file=None):
        """Restore the manifest from a backup file."""
        if backup_file is None:
            backups = [f for f in os.listdir(self.backup_dir) if f.startswith('manifest_backup_')]
            if not backups:
                return {'success': False, 'error': 'No backup files found'}
            backup_file = os.path.join(self.backup_dir, sorted(backups)[-1])

        try:
            with open(backup_file, 'r') as f:
                restored = json.load(f)
            self._manifest = restored if isinstance(restored, dict) else {}
            self._save_manifest()
            logger.info(f'Sanity manifest restored from {backup_file}: {len(self._manifest)} files')
            return {'success': True, 'restored_count': len(self._manifest), 'backup_file': backup_file}
        except Exception as e:
            logger.error(f'Sanity restore error: {e}')
            return {'success': False, 'error': str(e)}

    def list_files(self):
        """List all tracked files."""
        return {'success': True, 'files': list(self._manifest.values()), 'count': len(self._manifest)}

    def get_stats(self):
        """Get storage statistics."""
        instance_counts = {}
        total_size = 0
        for entry in self._manifest.values():
            idx = entry.get('instance_index')
            instance_counts[idx] = instance_counts.get(idx, 0) + 1
            total_size += entry.get('file_size', 0) or 0
        return {
            'success': True,
            'total_files': len(self._manifest),
            'instance_count': len(self.instances),
            'total_bytes': total_size,
            'distribution': instance_counts,
        }


sanity_service = SanityService()
