from fastapi import Request, HTTPException
from app.services.jwt_service import jwt_service
from app.services.redis_service import redis_service
from app.errors import UnauthorizedError, ErrorCode
from app.models import User
from app.logger import logger


async def get_current_user(request: Request):
    """Extract and validate the JWT token, load user with Redis caching."""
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
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.UNAUTHORIZED.value, "message": "Authentication failed"}})

    user_id = payload.get("userId")
    if not user_id:
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.INVALID_TOKEN.value, "message": "Invalid token payload"}})

    # Try Redis cache first to avoid DB query on every request
    cached_user = redis_service.cache_get_sync(f'user:{user_id}')
    if cached_user:
        if not cached_user.get('is_active', True):
            raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.UNAUTHORIZED.value, "message": "User account is inactive"}})
        request.state.user = {
            "id": cached_user["id"],
            "email": cached_user["email"],
            "username": cached_user["username"],
            "tokenId": payload.get("tokenId"),
            "role": cached_user.get("role", "USER") or "USER",
            "provider": cached_user.get("provider", "google") or "google",
        }
        return request.state.user

    # Fallback to DB
    user = User.query.filter_by(id=user_id).first()
    if not user:
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.USER_NOT_FOUND.value, "message": "User not found"}})
    if not getattr(user, 'is_active', True):
        raise HTTPException(401, detail={"success": False, "error": {"code": ErrorCode.UNAUTHORIZED.value, "message": "User account is inactive"}})

    # Cache user for future requests (5 min TTL)
    user_data = {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "role": getattr(user, "role", "USER") or "USER",
        "provider": getattr(user, "provider", "google") or "google",
        "is_active": getattr(user, "is_active", True),
    }
    redis_service.cache_set_sync(f'user:{user_id}', user_data, 300)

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
    """Dependency that requires specific roles. Supports USER, MODERATOR, ADMIN."""
    async def _dependency(request: Request):
        user = await get_current_user(request)
        user_role = user.get("role", "USER")
        if user_role not in allowed_roles:
            logger.warning(f'Permission denied for user {user["id"]}: requires {allowed_roles}, has {user_role}')
            raise HTTPException(403, detail={"success": False, "error": {"code": ErrorCode.FORBIDDEN.value, "message": "Insufficient permissions"}})
        return user
    return _dependency


def require_auth(f):
    return f
