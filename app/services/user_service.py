from datetime import datetime
from app.extensions import db
from app.logger import logger
from app.errors import NotFoundError, ConflictError, BadRequestError, ErrorCode
from app.models import User
from app.mappers import to_safe_user
from app.utils.sanitize import sanitize_display_name, sanitize_username, sanitize_bio, sanitize_url
from app.services.redis_service import redis_service


class UserService:
    """User service."""

    def get_user_by_id(self, user_id):
        user = User.query.filter_by(id=user_id).first()
        if not user:
            raise NotFoundError('User not found', ErrorCode.USER_NOT_FOUND)
        return to_safe_user(user)

    def get_user_by_username(self, username):
        user = User.query.filter_by(username=username.lower()).first()
        if not user:
            raise NotFoundError('User not found', ErrorCode.USER_NOT_FOUND)
        return to_safe_user(user)

    def update_profile(self, user_id, input_data):
        user = User.query.filter_by(id=user_id).first()
        if not user:
            raise NotFoundError('User not found', ErrorCode.USER_NOT_FOUND)

        update_data = {}

        if input_data.get('displayName') is not None:
            display_name = sanitize_display_name(input_data['displayName'])
            if len(display_name) == 0:
                raise BadRequestError('Display name cannot be empty')
            update_data['displayName'] = display_name

        if input_data.get('username') is not None:
            username = sanitize_username(input_data['username'])
            if len(username) < 3 or len(username) > 20:
                raise BadRequestError('Username must be 3-20 characters', ErrorCode.USERNAME_INVALID)
            import re
            if not re.match(r'^[a-z0-9_]+$', username):
                raise BadRequestError('Username must contain only lowercase letters, numbers, and underscores', ErrorCode.USERNAME_INVALID)
            if username != user.username:
                existing = User.query.filter_by(username=username).first()
                if existing:
                    raise ConflictError('Username is already taken', ErrorCode.USERNAME_TAKEN)
                update_data['username'] = username

        if input_data.get('avatar') is not None:
            avatar = sanitize_url(input_data['avatar']) if input_data['avatar'] else None
            update_data['avatar'] = avatar

        if input_data.get('bio') is not None:
            bio = sanitize_bio(input_data['bio']) if input_data['bio'] else None
            update_data['bio'] = bio

        if not update_data:
            return to_safe_user(user)

        for key, value in update_data.items():
            setattr(user, key, value)
        db.session.commit()

        redis_service.cache_delete_sync(f'user:{user_id}')
        redis_service.cache_delete_sync(f'user:username:{user.username}')

        logger.info(f'Profile updated for user {user_id}')
        return to_safe_user(user)

    def check_username_availability(self, username):
        sanitized = sanitize_username(username)
        if len(sanitized) < 3 or len(sanitized) > 20:
            return {'available': False, 'username': sanitized}
        import re
        if not re.match(r'^[a-z0-9_]+$', sanitized):
            return {'available': False, 'username': sanitized}
        if not re.match(r'^[a-z0-9]', sanitized) or not re.match(r'[a-z0-9]$', sanitized):
            return {'available': False, 'username': sanitized}

        cached = redis_service.cache_get_sync(f'username:check:{sanitized}')
        if cached is not None:
            return {'available': cached, 'username': sanitized}

        existing = User.query.filter_by(username=sanitized).first()
        available = existing is None
        redis_service.cache_set_sync(f'username:check:{sanitized}', available, 60)
        return {'available': available, 'username': sanitized}

    def search_users(self, query, limit=20, cursor=None):
        sanitized_query = query.strip().lower()
        if len(sanitized_query) == 0:
            return {'users': [], 'nextCursor': None, 'hasMore': False}

        take = min(limit, 50)
        base_query = User.query.filter(
            db.or_(
                User.username.contains(sanitized_query),
                User.email.contains(sanitized_query),
                User.displayName.contains(sanitized_query),
            )
        )

        if cursor:
            cursor_user = User.query.filter_by(id=cursor).first()
            if cursor_user:
                base_query = base_query.filter(User.username > cursor_user.username)

        users = base_query.order_by(User.username.asc()).limit(take + 1).all()

        has_more = len(users) > take
        result = users[:take] if has_more else users
        next_cursor = result[-1].id if has_more and result else None

        return {
            'users': [to_safe_user(u) for u in result],
            'nextCursor': next_cursor,
            'hasMore': has_more,
        }

    def update_online_status(self, user_id, is_online):
        user = User.query.filter_by(id=user_id).first()
        if user:
            user.isOnline = is_online
            user.lastSeen = datetime.utcnow()
            db.session.commit()

    def get_online_status(self, user_id):
        user = User.query.filter_by(id=user_id).first()
        if not user:
            raise NotFoundError('User not found', ErrorCode.USER_NOT_FOUND)
        return {'isOnline': user.isOnline, 'lastSeen': user.lastSeen}


user_service = UserService()