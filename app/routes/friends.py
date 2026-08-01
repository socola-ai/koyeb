from fastapi import APIRouter, Request, Depends
from app.services.friend_service import friend_service
from app.utils.response import send_success
from app.middleware.auth import get_current_user

router = APIRouter()

@router.post("/request")
async def send_request(request: Request, user=Depends(get_current_user)):
    body = await request.json()
    return send_success(friend_service.send_friend_request(user["id"], body["receiverId"], body.get("message")), 201, "Request sent")

@router.post("/request/{rid}/accept")
async def accept(rid: str, user=Depends(get_current_user)):
    return send_success(friend_service.accept_friend_request(rid, user["id"]), 200, "Accepted")

@router.post("/request/{rid}/reject")
async def reject(rid: str, user=Depends(get_current_user)):
    friend_service.reject_friend_request(rid, user["id"])
    return send_success(None, 200, "Rejected")

@router.post("/request/{rid}/cancel")
async def cancel(rid: str, user=Depends(get_current_user)):
    friend_service.cancel_friend_request(rid, user["id"])
    return send_success(None, 200, "Cancelled")

@router.delete("/{fid}")
async def remove(fid: str, user=Depends(get_current_user)):
    friend_service.remove_friend(user["id"], fid)
    return send_success(None, 200, "Removed")

@router.post("/block")
async def block(request: Request, user=Depends(get_current_user)):
    body = await request.json()
    friend_service.block_user(user["id"], body["userId"])
    return send_success(None, 200, "Blocked")

@router.delete("/block/{bid}")
async def unblock(bid: str, user=Depends(get_current_user)):
    friend_service.unblock_user(user["id"], bid)
    return send_success(None, 200, "Unblocked")

@router.get("")
@router.get("/")
async def list_friends(user=Depends(get_current_user)):
    result = friend_service.get_friends(user["id"])
    friends = []
    for f in result['friends']:
        if f['initiatorId'] == user["id"]:
            friends.append(f['receiver'])
        else:
            friends.append(f['initiator'])
    return send_success(friends, 200, "Friends")

@router.get("/requests/pending")
async def pending(user=Depends(get_current_user)):
    result = friend_service.get_friend_requests(user["id"])
    return send_success(result['requests'], 200, "Pending")

@router.get("/requests/outgoing")
async def outgoing(user=Depends(get_current_user)):
    result = friend_service.get_sent_friend_requests(user["id"])
    return send_success(result['requests'], 200, "Outgoing")

@router.get("/blocked")
async def blocked(user=Depends(get_current_user)):
    return send_success(friend_service.get_blocked_users(user["id"]), 200, "Blocked")

@router.get("/mutual/{oid}")
async def mutual(oid: str, user=Depends(get_current_user)):
    return send_success(friend_service.get_mutual_friends(user["id"], oid), 200, "Mutual")