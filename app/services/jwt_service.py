import jwt
import uuid as uuid_module
from datetime import datetime, timedelta
from app.config import config
from app.logger import logger
from app.errors import UnauthorizedError, ErrorCode
from app.extensions import db
from app.models import Session, User
from app.services.redis_service import redis_service


def _parse_datetime(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        return datetime.utcfromtimestamp(value)
    return None


class JwtService:
    """JWT service for token generation and verification."""

    def __init__(self):
        self.access_secret = config.JWT_SECRET
        self.refresh_secret = config.JWT_REFRESH_SECRET
        self.access_expires_in = config.JWT_ACCESS_EXPIRES_IN
        self.refresh_expires_in = config.JWT_REFRESH_EXPIRES_IN
        self.algorithm = getattr(config, 'JWT_ALGORITHM', 'HS256')
        self.issuer = getattr(config, 'JWT_ISSUER', 'chat-platform')
        self.audience = getattr(config, 'JWT_AUDIENCE', 'chat-platform-client')

    def _get_token_version(self, user_id):
        """Get the current token version for a user (for invalidation)."""
        cached = redis_service.cache_get_sync(f'token_version:{user_id}')
        if cached is not None:
            return int(cached)
        user = User.query.filter_by(id=user_id).first()
        version = getattr(user, 'token_version', 0) if user else 0
        redis_service.cache_set_sync(f'token_version:{user_id}', version, 3600)
        return version

    def generate_tokens(self, user_id, email, username, device_info=None, ip_address=None, role='USER', provider='google'):
        """Generate access and refresh tokens with token version for revocation."""
        token_id = str(uuid_module.uuid4())
        token_version = self._get_token_version(user_id)

        access_seconds = self._parse_expiry_to_seconds(self.access_expires_in)
        refresh_seconds = self._parse_expiry_to_seconds(self.refresh_expires_in)

        now = datetime.utcnow()
        access_payload = {
            'userId': user_id,
            'email': email,
            'username': username,
            'tokenId': token_id,
            'type': 'access',
            'role': role,
            'provider': provider,
            'tokenVersion': token_version,
            'iss': self.issuer,
            'aud': self.audience,
            'iat': int(now.timestamp()),
            'exp': int((now + timedelta(seconds=access_seconds)).timestamp()),
        }

        refresh_payload = {
            'userId': user_id,
            'email': email,
            'username': username,
            'tokenId': token_id,
            'type': 'refresh',
            'role': role,
            'provider': provider,
            'tokenVersion': token_version,
            'iss': self.issuer,
            'aud': self.audience,
            'iat': int(now.timestamp()),
            'exp': int((now + timedelta(seconds=refresh_seconds)).timestamp()),
        }

        access_token = jwt.encode(
            access_payload,
            self.access_secret,
            algorithm=self.algorithm,
        )

        refresh_token = jwt.encode(
            refresh_payload,
            self.refresh_secret,
            algorithm=self.algorithm,
        )

        expires_at = datetime.utcnow() + timedelta(seconds=refresh_seconds)

        session = Session(
            user_id=user_id,
            refresh_token=refresh_token,
            device_info=device_info,
            ip_address=ip_address,
            expires_at=expires_at,
        )
        db.session.add(session)
        db.session.commit()

        refresh_ttl = int((expires_at - datetime.utcnow()).total_seconds())
        redis_service.set_session_sync(
            token_id,
            {'userId': user_id, 'email': email, 'username': username, 'refreshToken': refresh_token, 'sessionId': session.id},
            refresh_ttl,
        )

        logger.info(f'Tokens generated successfully for user {user_id}')

        return {
            'accessToken': access_token,
            'refreshToken': refresh_token,
            'expiresIn': access_seconds,
        }

    def verify_access_token(self, token):
        """Verify an access token."""
        try:
            decoded = jwt.decode(
                token,
                self.access_secret,
                algorithms=[self.algorithm],
                issuer=self.issuer,
                audience=self.audience,
            )
            if decoded.get('type') != 'access':
                raise UnauthorizedError('Invalid token type', ErrorCode.INVALID_TOKEN)
            return decoded
        except jwt.ExpiredSignatureError:
            raise UnauthorizedError('Token expired', ErrorCode.TOKEN_EXPIRED)
        except jwt.InvalidTokenError:
            raise UnauthorizedError('Invalid token', ErrorCode.INVALID_TOKEN)

    def verify_refresh_token(self, token):
        """Verify a refresh token."""
        try:
            decoded = jwt.decode(
                token,
                self.refresh_secret,
                algorithms=[self.algorithm],
                issuer=self.issuer,
                audience=self.audience,
            )
            if decoded.get('type') != 'refresh':
                raise UnauthorizedError('Invalid token type', ErrorCode.INVALID_TOKEN)
            return decoded
        except jwt.ExpiredSignatureError:
            raise UnauthorizedError('Refresh token expired', ErrorCode.REFRESH_TOKEN_EXPIRED)
        except jwt.InvalidTokenError:
            raise UnauthorizedError('Invalid refresh token', ErrorCode.REFRESH_TOKEN_INVALID)

    def refresh_tokens(self, refresh_token):
        """Refresh tokens."""
        decoded = self.verify_refresh_token(refresh_token)

        session = Session.query.filter_by(refresh_token=refresh_token).first()

        if not session:
            raise UnauthorizedError('Refresh token not found', ErrorCode.REFRESH_TOKEN_INVALID)

        if session.revoked_at:
            logger.warning(f'Refresh token reuse detected for user {session.user_id}')
            self.revoke_all_user_sessions(session.user_id)
            raise UnauthorizedError('Refresh token has been revoked', ErrorCode.REFRESH_TOKEN_INVALID)

        if session.expires_at < datetime.utcnow():
            raise UnauthorizedError('Refresh token expired', ErrorCode.REFRESH_TOKEN_EXPIRED)

        session.revoked_at = datetime.utcnow()
        db.session.commit()

        redis_service.delete_session_sync(decoded['tokenId'])

        return self.generate_tokens(
            decoded['userId'],
            decoded['email'],
            decoded['username'],
            session.device_info,
            session.ip_address,
            role=decoded.get('role', 'USER'),
            provider=decoded.get('provider', 'google'),
        )

    def revoke_session(self, refresh_token):
        """Revoke a session."""
        session = Session.query.filter_by(refresh_token=refresh_token).first()
        if session and not session.revoked_at:
            session.revoked_at = datetime.utcnow()
            db.session.commit()
            try:
                decoded = self.verify_refresh_token(refresh_token)
                redis_service.delete_session_sync(decoded['tokenId'])
            except Exception:
                pass
            logger.info(f'Session revoked for user {session.user_id}')

    def revoke_all_user_sessions(self, user_id):
        """Revoke all sessions for a user."""
        sessions = Session.query.filter_by(user_id=user_id, revoked_at=None).all()
        for session in sessions:
            session.revoked_at = datetime.utcnow()
        db.session.commit()
        logger.info(f'All sessions revoked for user {user_id}')

    def cleanup_expired_sessions(self):
        """Clean up expired sessions."""
        expired = Session.query.filter(Session.expires_at < datetime.utcnow()).all()
        for session in expired:
            db.session.delete(session)
        db.session.commit()
        if expired:
            logger.info(f'Expired sessions cleaned up: {len(expired)}')

    def _parse_expiry_to_seconds(self, expiry):
        """Parse expiry string to seconds."""
        import re
        match = re.match(r'^(\d+)([smhdw])$', expiry)
        if not match:
            return 900

        value = int(match.group(1))
        unit = match.group(2)

        multipliers = {
            's': 1,
            'm': 60,
            'h': 3600,
            'd': 86400,
            'w': 604800,
        }

        return value * multipliers.get(unit, 60)


jwt_service = JwtService()