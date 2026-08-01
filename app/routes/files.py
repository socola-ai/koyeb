from fastapi import APIRouter, Request, Depends, UploadFile, File
from app.services.storage_service import storage_service
from app.utils.response import send_success
from app.errors import BadRequestError
from app.middleware.auth import get_current_user, require_roles
from app.logger import logger

router = APIRouter()


@router.post("/upload")
async def upload_file(file: UploadFile = File(...), user=Depends(get_current_user)):
    """Upload a file/image/video to Sanity storage (round-robin across 10 instances)."""
    if not file or not file.filename:
        raise BadRequestError('No file provided. Attach a file under the "file" field.')

    file_bytes = await file.read()
    if not file_bytes or len(file_bytes) == 0:
        raise BadRequestError('The uploaded file is empty.')

    mime_type = file.content_type or 'application/octet-stream'
    original_name = file.filename or 'file'

    try:
        result = storage_service.upload_bytes(file_bytes, mime_type, original_name)
        if result.get('success'):
            # Return a flat data object that the frontend expects:
            # { url, mimeType, fileName, fileSize, assetId }
            data = {
                'url': result.get('url'),
                'mimeType': result.get('mimeType', mime_type),
                'fileName': result.get('filename', original_name),
                'fileSize': result.get('fileSize', len(file_bytes)),
                'assetId': result.get('assetId'),
            }
            return send_success(data, 201, "File uploaded successfully")
        raise BadRequestError(result.get('error', 'Upload failed'))
    except BadRequestError:
        raise
    except Exception as e:
        logger.error(f'File upload failed: {e}')
        raise BadRequestError('File upload failed. Please try again.')


@router.delete("/{asset_id}")
async def delete_file(asset_id: str, user=Depends(require_roles('ADMIN', 'OWNER'))):
    """Delete a file from Sanity storage."""
    result = storage_service.delete_asset(asset_id)
    if result.get('success'):
        return send_success(result, 200, "File deleted")
    raise BadRequestError(result.get('error', 'Delete failed'))


@router.get("/list")
async def list_files(user=Depends(require_roles('ADMIN', 'OWNER'))):
    """List all tracked files."""
    return send_success(storage_service.list_files(), 200, "Files listed")


@router.get("/stats")
async def get_stats(user=Depends(require_roles('ADMIN', 'OWNER'))):
    """Get storage statistics."""
    return send_success(storage_service.get_stats(), 200, "Stats retrieved")


@router.post("/backup")
async def backup(user=Depends(require_roles('ADMIN', 'OWNER'))):
    """Backup the manifest to the backup directory."""
    result = storage_service.backup_all()
    if result.get('success'):
        return send_success(result, 200, "Backup completed")
    raise BadRequestError(result.get('error', 'Backup failed'))


@router.post("/restore")
async def restore(request: Request, user=Depends(require_roles('ADMIN', 'OWNER'))):
    """Restore the manifest from a backup file."""
    body = await request.json()
    backup_file = body.get('backupFile')
    result = storage_service.restore_from_backup(backup_file)
    if result.get('success'):
        return send_success(result, 200, "Restore completed")
    raise BadRequestError(result.get('error', 'Restore failed'))
