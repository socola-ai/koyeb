from fastapi import APIRouter, Request, Depends
from app.services.message_service import message_service
from app.utils.response import send_success, send_paginated
from app.middleware.auth import get_current_user

router = APIRouter()

@router.post("/")
async def send_msg(request: Request, user=Depends(get_current_user)):
    body = await request.json()
    return send_success(message_service.send_message(
        user["id"], body["conversationId"], body["content"], body.get("type", "TEXT"),
        body.get("replyToId"), body.get("attachments")
    ), 201, "Sent")

@router.get("/history/{cid}")
async def history(cid: str, limit: int = 50, cursor: str = None, user=Depends(get_current_user)):
    r = message_service.get_messages(cid, user["id"], limit, cursor)
    return send_paginated(r["messages"], {"nextCursor": r["nextCursor"], "hasNext": r["hasMore"]})

@router.put("/{mid}")
async def edit(mid: str, request: Request, user=Depends(get_current_user)):
    body = await request.json()
    return send_success(message_service.edit_message(mid, user["id"], body["content"]), 200, "Edited")

@router.delete("/{mid}")
async def delete(mid: str, user=Depends(get_current_user)):
    return send_success(message_service.delete_message(mid, user["id"]), 200, "Deleted")

@router.get("/{mid}")
async def get_msg(mid: str, user=Depends(get_current_user)):
    return send_success(None, 200, "Retrieved")

@router.post("/{mid}/seen")
async def seen(mid: str, request: Request, user=Depends(get_current_user)):
    body = await request.json()
    message_service.mark_as_read(body.get("conversationId", ""), mid, user["id"])
    return send_success(None, 200, "Seen")

@router.post("/{mid}/delivered")
async def delivered(mid: str, user=Depends(get_current_user)):
    return send_success(None, 200, "Delivered")