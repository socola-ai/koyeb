import random
from datetime import datetime
from app.extensions import db
from app.logger import logger
from app.errors import ConflictError, NotFoundError, ErrorCode
from app.models import User, OAuthAccount
from app.mappers import to_safe_user
from app.utils.sanitize import sanitize_display_name, sanitize_email, sanitize_username
from app.services.jwt_service import jwt_service
from app.services.google_service import google_auth_service


class AuthService:
    """Authentication service."""

    def authenticate_with_google(self, id_token, device_info=None, ip_address=None):
        """Authenticate user with Google ID token."""
        google_user_info = google_auth_service.verify_id_token(id_token)

        return self._authenticate_with_user_info(google_user_info, device_info, ip_address)

    def authenticate_with_google_code(self, code, device_info=None, ip_address=None):
        """Exchange an OAuth authorization code and authenticate the Google user."""
        google_user_info = google_auth_service.get_user_info_from_code(code)

        return self._authenticate_with_user_info(google_user_info, device_info, ip_address)

    def _authenticate_with_user_info(self, google_user_info, device_info=None, ip_address=None):
        """Apply the existing user lookup, provisioning, and token logic."""

        is_new_user = False
        user = None
        account = OAuthAccount.query.filter_by(provider='google', provider_user_id=google_user_info['googleId']).first()
        if account:
            user = account.user
        else:
            existing_by_email = User.query.filter_by(email=sanitize_email(google_user_info['email'])).first()
            if existing_by_email:
                user = existing_by_email
            else:
                is_new_user = True
                username = self._generate_unique_username(google_user_info)
                user = User(
                    google_id=google_user_info['googleId'],
                    email=sanitize_email(google_user_info['email']),
                    username=username,
                    display_name=sanitize_display_name(google_user_info['displayName']),
                    avatar=google_user_info.get('avatar'),
                    provider='google',
                    provider_user_id=google_user_info['googleId'],
                    email_verified=bool(google_user_info.get('emailVerified', False)),
                    is_active=True,
                    role='USER',
                    last_login=datetime.utcnow(),
                )
                db.session.add(user)
                db.session.flush()

        if not user:
            raise ConflictError('Unable to provision Google account', ErrorCode.CONFLICT)

        user.last_login = datetime.utcnow()
        user.provider = 'google'
        user.provider_user_id = google_user_info['googleId']
        user.email_verified = bool(google_user_info.get('emailVerified', False))
        user.email = sanitize_email(google_user_info['email'])
        user.display_name = sanitize_display_name(google_user_info['displayName'])
        user.avatar = google_user_info.get('avatar') or user.avatar
        if not user.username:
            user.username = self._generate_unique_username(google_user_info)
        if user.id and not OAuthAccount.query.filter_by(provider='google', provider_user_id=google_user_info['googleId']).first():
            db.session.add(OAuthAccount(user_id=user.id, provider='google', provider_user_id=google_user_info['googleId'], email=user.email, email_verified=user.email_verified))
        db.session.commit()

        logger.info(f'Google OAuth login completed for user {user.id}')

        tokens = jwt_service.generate_tokens(
            user.id, user.email, user.username, device_info, ip_address, role=user.role or 'USER', provider=user.provider or 'google'
        )

        return {
            'user': to_safe_user(user),
            'tokens': tokens,
            'isNewUser': is_new_user,
        }

    def refresh_tokens(self, refresh_token):
        """Refresh tokens."""
        return jwt_service.refresh_tokens(refresh_token)

    def logout(self, refresh_token):
        """Logout user."""
        jwt_service.revoke_session(refresh_token)

    def logout_all(self, user_id):
        """Logout from all devices."""
        jwt_service.revoke_all_user_sessions(user_id)

    def get_current_user(self, user_id):
        """Get current user."""
        user = User.query.filter_by(id=user_id).first()
        if not user:
            raise NotFoundError('User not found', ErrorCode.USER_NOT_FOUND)
        if not getattr(user, 'is_active', True):
            raise ConflictError('User account is inactive', ErrorCode.CONFLICT)
        return to_safe_user(user)

    def get_sessions(self, user_id):
        """Return active sessions for a user."""
        from app.models import Session
        sessions = Session.query.filter_by(userId=user_id).order_by(Session.createdAt.desc()).all()
        return [{
            'id': session.id,
            'deviceInfo': session.deviceInfo,
            'ipAddress': session.ipAddress,
            'createdAt': session.createdAt.isoformat() if session.createdAt else None,
            'expiresAt': session.expiresAt.isoformat() if session.expiresAt else None,
            'revokedAt': session.revokedAt.isoformat() if session.revokedAt else None,
            'isRevoked': bool(session.revokedAt),
        } for session in sessions]

    def revoke_session(self, session_id, user_id):
        """Revoke a specific session for a user."""
        from app.models import Session
        session = Session.query.filter_by(id=session_id, userId=user_id).first()
        if not session:
            raise NotFoundError('Session not found', ErrorCode.NOT_FOUND)
        if not session.revokedAt:
            session.revokedAt = datetime.utcnow()
            db.session.commit()
        return {'id': session.id}

    def _generate_unique_username(self, google_user_info):
        """Generate a unique username."""
        if google_user_info.get('firstName'):
            base_name = sanitize_username(google_user_info['firstName'])
        else:
            email_prefix = google_user_info['email'].split('@')[0]
            base_name = sanitize_username(email_prefix)

        if len(base_name) < 3:
            base_name = base_name + 'user'

        username = base_name
        attempt = 0

        while attempt < 100:
            existing = User.query.filter_by(username=username).first()
            if not existing:
                return username
            attempt += 1
            random_num = random.randint(0, 9999)
            username = f'{base_name}{random_num}'

        fallback = f'u{google_user_info["googleId"][:15]}'
        return sanitize_username(fallback)


auth_service = AuthService()
