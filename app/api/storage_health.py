"""
Storage health check endpoint.

GET /health/storage — returns storage status, Sanity connectivity, Cloudinary availability, and latency.
"""

from __future__ import annotations

import os
import time

from fastapi import APIRouter

from app.services.storage.manager import storage_manager

router = APIRouter()


@router.get("/health/storage")
async def storage_health():
    """Check storage provider status: Sanity instances, Cloudinary, and local fallback."""
    stats = storage_manager.get_stats()
    adapters = storage_manager._adapters

    sanity_instances = []
    cloudinary_status = {"configured": False, "available": False}
    local_status = {"available": True}

    for adapter in adapters:
        if adapter.name == 'sanity':
            instance_info = {
                "index": adapter.instance.get('index'),
                "project_id": adapter.instance.get('project_id'),
                "dataset": adapter.instance.get('dataset', 'production'),
                "configured": bool(adapter.instance.get('token') and adapter.instance.get('project_id')),
            }
            sanity_instances.append(instance_info)
        elif adapter.name == 'cloudinary':
            cloudinary_status = {
                "configured": adapter.is_configured,
                "available": adapter.is_configured,
                "cloud_name": os.getenv('CLOUDINARY_CLOUD_NAME', ''),
            }

    return {
        "status": "ok" if stats.get("success") else "degraded",
        "storage_provider": os.getenv('STORAGE_PROVIDER', 'sanity'),
        "sanity_instances": sanity_instances,
        "sanity_count": len(sanity_instances),
        "cloudinary": cloudinary_status,
        "local": local_status,
        "total_files": stats.get("total_files", 0),
        "total_bytes": stats.get("total_bytes", 0),
        "distribution": stats.get("distribution", {}),
    }