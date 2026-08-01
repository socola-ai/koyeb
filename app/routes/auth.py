import secrets
from fastapi import APIRouter, Request, Depends
from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
from app.config import config
from app.services.auth_service import auth_service
from app.services.google_service import google_auth_service
from app.utils.response import send_success, get_client_ip
from app.middleware.auth import get_current_user

router = APIRouter()

@router.post("/google")
async def google_auth(request: Request):
    body = await request.json()
    result = auth_service.authenticate_with_google(body.get("idToken", ""), request.headers.get("user-agent", "unknown"), get_client_ip(request))
    return send_success({"user": result["user"], "accessToken": result["tokens"]["accessToken"], "refreshToken": result["tokens"]["refreshToken"], "expiresIn": result["tokens"]["expiresIn"]}, 200, "Login successful")

@router.post("/google/code")
async def google_auth_code(request: Request):
    body = await request.json()
    result = auth_service.authenticate_with_google_code(body.get("code", ""), request.headers.get("user-agent", "unknown"), get_client_ip(request))
    return send_success({"user": result["user"], "accessToken": result["tokens"]["accessToken"], "refreshToken": result["tokens"]["refreshToken"], "expiresIn": result["tokens"]["expiresIn"]}, 200, "Login successful")

@router.post("/refresh")
async def refresh_token(request: Request):
    body = await request.json()
    return send_success(auth_service.refresh_tokens(body.get("refreshToken", "")), 200, "Token refreshed")

@router.post("/logout")
async def logout(request: Request):
    body = await request.json()
    auth_service.logout(body.get("refreshToken", ""))
    return send_success(None, 200, "Logged out")

@router.post("/logout-all")
async def logout_all(user=Depends(get_current_user)):
    auth_service.logout_all(user["id"])
    return send_success(None, 200, "Logged out from all devices")

@router.get("/me")
async def get_me(user=Depends(get_current_user)):
    return send_success(auth_service.get_current_user(user["id"]), 200, "User retrieved")

@router.get("/sessions")
async def get_sessions(user=Depends(get_current_user)):
    return send_success(auth_service.get_sessions(user["id"]), 200, "Sessions retrieved")

@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, user=Depends(get_current_user)):
    return send_success(auth_service.revoke_session(session_id, user["id"]), 200, "Session revoked")

@router.get("/google-url")
async def google_url():
    state = secrets.token_hex(16)
    return send_success({"url": google_auth_service.get_auth_url(state), "state": state}, 200, "Google OAuth URL")

@router.get("/google/callback")
async def google_callback(request: Request):
    """Forward Google's code to the static frontend callback."""
    query = urlencode(dict(request.query_params))
    target = f'{config.CLIENT_URL.rstrip("/")}/auth/callback'
    return RedirectResponse(f'{target}?{query}' if query else target)
