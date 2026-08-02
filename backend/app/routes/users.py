from fastapi import APIRouter, Request, Depends, Query
from app.services.user_service import user_service
from app.utils.response import send_success, send_paginated
from app.middleware.auth import get_current_user

router = APIRouter()

@router.get("/me")
async def get_me(user=Depends(get_current_user)):
    return send_success(user_service.get_user_by_id(user["id"]), 200, "Profile retrieved")

@router.put("/me")
async def update_me(request: Request, user=Depends(get_current_user)):
    body = await request.json()
    return send_success(user_service.update_profile(user["id"], body), 200, "Profile updated")

@router.get("/search")
async def search(query: str = Query(...), limit: int = 20, user=Depends(get_current_user)):
    r = user_service.search_users(query, limit)
    return send_paginated(r["users"], {"nextCursor": r["nextCursor"], "hasNext": r["hasMore"]})

@router.get("/username-check/{username}")
async def check_username(username: str, user=Depends(get_current_user)):
    return send_success(user_service.check_username_availability(username), 200, "Checked")

@router.get("/{user_id}")
async def get_user(user_id: str, user=Depends(get_current_user)):
    return send_success(user_service.get_user_by_id(user_id), 200, "User retrieved")
