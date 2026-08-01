# Sanity Media Storage

The backend uses Sanity as its primary media storage provider with **round-robin across up to 10 instances** for high availability and increased storage capacity.

## Configuration

Set the following environment variables for each Sanity instance you want to activate:

```
STORAGE_PROVIDER=sanity

SANITY_1_PROJECT_ID=your-project-id
SANITY_1_TOKEN=your-write-token
SANITY_1_DATASET=production

SANITY_2_PROJECT_ID=...
SANITY_2_TOKEN=...
SANITY_2_DATASET=production
```

Repeat for `SANITY_3_*` through `SANITY_10_*`. Only instances with a non-empty `SANITY_<N>_PROJECT_ID` are activated.

## How It Works

1. **Round-robin**: Uploads are distributed evenly across all configured instances.
2. **Failover**: If an instance fails, the next one is tried automatically.
3. **Local fallback**: If all Sanity instances fail, the file is saved to local disk.
4. **Manifest**: A JSON manifest tracks which file is on which instance (for deletion).
5. **CDN URLs**: Files are served from `https://cdn.sanity.io/images/<project>/<dataset>/<asset>` (images) or `https://cdn.sanity.io/files/...` (other files).

## Security

- Keep tokens **server-side only** — never expose them in frontend code.
- Tokens should have **write** permissions for the assets API.
- **Rotate** tokens immediately if they have been exposed.
- Use separate tokens per instance for easier rotation.

## API Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/files/upload` | User | Upload a file → Sanity round-robin |
| `DELETE` | `/api/files/{asset_id}` | Admin/Owner | Delete a file from its Sanity instance |
| `GET` | `/api/files/list` | Admin/Owner | List all tracked files |
| `GET` | `/api/files/stats` | Admin/Owner | Storage statistics (per-instance distribution) |
| `POST` | `/api/files/backup` | Admin/Owner | Backup the manifest |
| `POST` | `/api/files/restore` | Admin/Owner | Restore from a backup |

## Files

- `koyeb/app/services/storage/providers.py` — `SanityStorageAdapter` class
- `koyeb/app/services/storage/manager.py` — Round-robin + manifest management
- `koyeb/app/services/storage/base.py` — Validation, errors, URL builder
- `koyeb/app/services/sanity_service.py` — Standalone Sanity service (legacy, not used by routes)
- `koyeb/app/config/__init__.py` — Sanity instance configuration from env vars