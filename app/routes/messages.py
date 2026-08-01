from fastapi import APIRouter, Request, Depends, Query
from app.services.message_service import message_service
from app.extensions import db
from app.models import Message, ConversationMember
from app.mappers import to_message_with_relations
from app.utils.response import send_success, send_paginated
from app.middleware.auth import get_current_user

router = APIRouter()

@router.post("")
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

@router.get("/search")
async def search_messages(q: str = Query(...), conversationId: str = Query(None), limit: int = 20, user=Depends(get_current_user)):
    """Search messages by content. Optionally filter by conversation."""
    query = Message.query.filter(Message.content.ilike(f'%{q}%'))
    if conversationId:
        member = ConversationMember.query.filter_by(conversationId=conversationId, userId=user["id"]).first()
        if not member:
            return send_paginated([], {"nextCursor": None, "hasNext": False})
        query = query.filter(Message.conversationId == conversationId)
    messages = query.order_by(Message.createdAt.desc()).limit(limit).all()
    return send_paginated([to_message_with_relations(m) for m in messages], {"nextCursor": None, "hasNext": False})

@router.put("/{mid}")
async def edit(mid: str, request: Request, user=Depends(get_current_user)):
    body = await request.json()
    return send_success(message_service.edit_message(mid, user["id"], body["content"]), 200, "Edited")

@router.delete("/{mid}")
async def delete(mid: str, user=Depends(get_current_user)):
    return send_success(message_service.delete_message(mid, user["id"]), 200, "Deleted")

@router.get("/{mid}")
async def get_msg(mid: str, user=Depends(get_current_user)):
    message = Message.query.filter_by(id=mid).first()
    if not message:
        return send_success(None, 200, "Not found")
    return send_success(to_message_with_relations(message), 200, "Retrieved")

@router.post("/{mid}/seen")
async def seen(mid: str, request: Request, user=Depends(get_current_user)):
    body = await request.json()
    message_service.mark_as_read(body.get("conversationId", ""), mid, user["id"])
    return send_success(None, 200, "Seen")

@router.post("/{mid}/delivered")
async def delivered(mid: str, user=Depends(get_current_user)):
    return send_success(None, 200, "Delivered")
