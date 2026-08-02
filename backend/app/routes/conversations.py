from fastapi import APIRouter, Request, Depends
from app.services.conversation_service import conversation_service
from app.services.redis_service import redis_service
from app.utils.response import send_success
from app.middleware.auth import get_current_user

router = APIRouter()

@router.get("")
@router.get("/")
async def list_convs(user=Depends(get_current_user)):
    result = conversation_service.get_user_conversations(user["id"])
    return send_success(result['conversations'], 200, "Conversations")

@router.post("")
@router.post("/")
async def create_conv(request: Request, user=Depends(get_current_user)):
    body = await request.json()
    c = conversation_service.create_conversation(
        user["id"], body["type"], body["participantIds"], body.get("title")
    )
    return send_success(c, 201, "Created")

@router.get("/{cid}")
async def get_conv(cid: str, user=Depends(get_current_user)):
    return send_success(conversation_service.get_conversation(cid, user["id"]), 200, "Retrieved")

@router.post("/{cid}/read")
async def mark_read(cid: str, request: Request, user=Depends(get_current_user)):
    body = await request.json()
    conversation_service.mark_as_read(cid, user["id"], body.get("messageId"))
    return send_success(None, 200, "Marked read")

@router.get("/unread/count")
async def unread_count(user=Depends(get_current_user)):
    """Get total unread count across all conversations (from Redis)."""
    counts = await redis_service.get_all_unread_counts(user["id"])
    total = sum(counts.values())
    return send_success({"count": total, "byConversation": counts}, 200, "Unread count")

@router.delete("/{cid}")
async def delete_conv(cid: str, user=Depends(get_current_user)):
    return send_success(None, 200, "Deleted")
