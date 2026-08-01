from fastapi import APIRouter, Depends
from app.services.notification_service import notification_service
from app.utils.response import send_success, send_paginated
from app.middleware.auth import get_current_user

router = APIRouter()

@router.get("")
@router.get("/")
async def list_notifs(limit: int = 20, cursor: str = None, unread_only: bool = False, user=Depends(get_current_user)):
    r = notification_service.get_user_notifications(user["id"], limit, cursor, unread_only)
    return send_paginated(r["notifications"], {"nextCursor": r["nextCursor"], "hasNext": r["hasMore"]})

@router.get("/unread/count")
async def unread_count(user=Depends(get_current_user)):
    return send_success({"count": notification_service.get_unread_count(user["id"])}, 200, "Count")

@router.post("/{nid}/read")
async def mark_read(nid: str, user=Depends(get_current_user)):
    notification_service.mark_as_read(user["id"], nid)
    return send_success(None, 200, "Read")

@router.post("/read/all")
async def read_all(user=Depends(get_current_user)):
    notification_service.mark_all_as_read(user["id"])
    return send_success(None, 200, "All read")
