import secrets
from fastapi import APIRouter, Request, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from urllib.parse import urlencode
from app.config import config
from app.services.auth_service import auth_service
from app.services.google_service import google_auth_service
from app.services.rate_limit import rate_limit_service
from app.utils.response import send_success, get_client_ip
from app.middleware.auth import get_current_user
from app.errors import BadRequestError, UnauthorizedError
from app.logger import logger

router = APIRouter()


@router.post("/google")
async def google_auth(request: Request):
    """Authenticate with Google ID token."""
    ip = get_client_ip(request)
    # Rate limit login attempts
    rl = await rate_limit_service.check_login(ip)
    if not rl["allowed"]:
        return JSONResponse(status_code=429, content={"success": False, "error": {"code": "RATE_LIMIT", "message": "Too many login attempts"}})
    body = await request.json()
    result = auth_service.authenticate_with_google(body.get("idToken", ""), request.headers.get("user-agent", "unknown"), ip)
    return send_success({"user": result["user"], "accessToken": result["tokens"]["accessToken"], "refreshToken": result["tokens"]["refreshToken"], "expiresIn": result["tokens"]["expiresIn"]}, 200, "Login successful")


@router.post("/google/code")
async def google_auth_code(request: Request):
    """Authenticate with Google authorization code."""
    ip = get_client_ip(request)
    rl = await rate_limit_service.check_oauth_callback(ip)
    if not rl["allowed"]:
        return JSONResponse(status_code=429, content={"success": False, "error": {"code": "RATE_LIMIT", "message": "Too many OAuth attempts"}})
    body = await request.json()
    result = auth_service.authenticate_with_google_code(body.get("code", ""), request.headers.get("user-agent", "unknown"), ip)
    return send_success({"user": result["user"], "accessToken": result["tokens"]["accessToken"], "refreshToken": result["tokens"]["refreshToken"], "expiresIn": result["tokens"]["expiresIn"]}, 200, "Login successful")


@router.post("/refresh")
async def refresh_token(request: Request):
    """Refresh access token using refresh token."""
    body = await request.json()
    return send_success(auth_service.refresh_tokens(body.get("refreshToken", "")), 200, "Token refreshed")


@router.post("/logout")
async def logout(request: Request):
    """Logout from current session."""
    body = await request.json()
    auth_service.logout(body.get("refreshToken", ""))
    return send_success(None, 200, "Logged out")


@router.post("/logout-all")
async def logout_all(user=Depends(get_current_user)):
    """Logout from all devices."""
    auth_service.logout_all(user["id"])
    return send_success(None, 200, "Logged out from all devices")


@router.get("/me")
async def get_me(user=Depends(get_current_user)):
    """Get current authenticated user."""
    return send_success(auth_service.get_current_user(user["id"]), 200, "User retrieved")


@router.get("/sessions")
async def get_sessions(user=Depends(get_current_user)):
    """List all active sessions for the current user."""
    return send_success(auth_service.get_sessions(user["id"]), 200, "Sessions retrieved")


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, user=Depends(get_current_user)):
    """Revoke a specific session."""
    return send_success(auth_service.revoke_session(session_id, user["id"]), 200, "Session revoked")


@router.get("/google-url")
async def google_url():
    """Generate Google OAuth URL with CSRF state stored in Redis."""
    state = await google_auth_service.generate_state()
    return send_success({"url": google_auth_service.get_auth_url(state), "state": state}, 200, "Google OAuth URL")


@router.get("/google/callback")
async def google_callback(request: Request):
    """Handle Google OAuth callback - verify state, redirect to frontend with code+state."""
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error:
        target = f'{config.CLIENT_URL.rstrip("/")}/auth/callback?error={error}'
        return RedirectResponse(target)

    if not code or not state:
        target = f'{config.CLIENT_URL.rstrip("/")}/auth/callback?error=missing_params'
        return RedirectResponse(target)

    # Verify CSRF state (single-use, stored in Redis)
    state_valid = await google_auth_service.verify_state(state)
    if not state_valid:
        logger.warning('OAuth callback rejected: invalid or expired state')
        target = f'{config.CLIENT_URL.rstrip("/")}/auth/callback?error=invalid_state'
        return RedirectResponse(target)

    # Redirect to frontend with code+state — frontend will call /api/auth/google/code
    query = urlencode({"code": code, "state": state})
    target = f'{config.CLIENT_URL.rstrip("/")}/auth/callback?{query}'
    return RedirectResponse(target)
