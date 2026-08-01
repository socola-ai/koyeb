from fastapi import APIRouter, Request, Depends
from app.services.upload_service import upload_service
from app.utils.response import send_success
from app.middleware.auth import get_current_user

router = APIRouter()

@router.post("/detect")
async def detect(request: Request, user=Depends(get_current_user)):
    body = await request.json()
    return send_success(upload_service.detect_metadata(body["url"]), 200, "Detected")

@router.post("/detect-content")
async def detect_content(request: Request, user=Depends(get_current_user)):
    body = await request.json()
    return send_success(upload_service.detect_media_in_content(body["content"]), 200, "Detected")
