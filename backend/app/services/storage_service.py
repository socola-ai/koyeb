from app.services.storage.manager import storage_manager


class StorageService:
    def upload_bytes(self, file_bytes, mime_type, filename, provider='auto', metadata=None):
        return storage_manager.upload_bytes(file_bytes, mime_type, filename, provider=provider, metadata=metadata)

    def delete_asset(self, asset_id):
        return storage_manager.delete_asset(asset_id)

    def backup_all(self):
        return storage_manager.backup_all()

    def restore_from_backup(self, backup_file=None):
        return storage_manager.restore_from_backup(backup_file)

    def list_files(self):
        return storage_manager.list_files()

    def get_stats(self):
        return storage_manager.get_stats()


storage_service = StorageService()
