from fastapi import Request, HTTPException
from app.services.jwt_service import jwt_service
from app.errors import UnauthorizedError, ErrorCode
from app.models import User


async def get_current_user(request: Request):
    auth = request.headers.get("Authorization")
    if not auth:
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.UNAUTHORIZED.value, "message": "Authorization required"}})

    parts = auth.split(" ")
    if len(parts) != 2 or parts[0] != "Bearer":
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.INVALID_TOKEN.value, "message": "Bearer token required"}})

    try:
        payload = jwt_service.verify_access_token(parts[1])
    except UnauthorizedError as e:
        raise HTTPException(401, detail={"success": False, "error": {"code": e.code.value, "message": e.message}})
    except Exception:
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.UNAUTHORIZED.value, "message": "Auth failed"}})

    user = User.query.filter_by(id=payload.get("userId")).first()
    if not user:
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.USER_NOT_FOUND.value, "message": "User not found"}})
    if not getattr(user, 'is_active', True):
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.UNAUTHORIZED.value, "message": "User account is inactive"}})

    request.state.user = {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "tokenId": payload.get("tokenId"),
        "role": getattr(user, "role", "USER") or "USER",
        "provider": getattr(user, "provider", "google") or "google",
    }
    return request.state.user


def require_roles(*allowed_roles):
    async def _dependency(request: Request):
        user = await get_current_user(request)
        if user.get("role") not in allowed_roles:
            raise HTTPException(403, detail={"success": False, "error": {"code": ErrorCode.FORBIDDEN.value, "message": "Insufficient permissions"}})
        return user
    return _dependency


def require_auth(f):
    return f
