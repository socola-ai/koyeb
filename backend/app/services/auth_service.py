import random
from datetime import datetime
from app.extensions import db, AsyncSessionLocal
from app.logger import logger
from app.errors import ConflictError, NotFoundError, ErrorCode
from app.models import User, OAuthAccount
from app.mappers import to_safe_user
from app.utils.sanitize import sanitize_display_name, sanitize_email, sanitize_username
from app.services.jwt_service import jwt_service
from app.services.google_service import google_auth_service
from sqlalchemy import select


class AuthService:
    """Authentication service."""

    async def authenticate_with_google(self, id_token, device_info=None, ip_address=None):
        """Authenticate user with Google ID token."""
        google_user_info = google_auth_service.verify_id_token(id_token)
        return await self._authenticate_with_user_info(google_user_info, device_info, ip_address)

    async def authenticate_with_google_code(self, code, device_info=None, ip_address=None):
        """Exchange an OAuth authorization code and authenticate the Google user."""
        google_user_info = google_auth_service.get_user_info_from_code(code)
        return await self._authenticate_with_user_info(google_user_info, device_info, ip_address)

    async def _authenticate_with_user_info(self, google_user_info, device_info=None, ip_address=None):
        """Apply the existing user lookup, provisioning, and token logic."""
        is_new_user = False
        user = None

        async with AsyncSessionLocal() as session:
            # Check for existing OAuth account
            result = await session.execute(
                select(OAuthAccount).where(
                    OAuthAccount.provider == 'google',
                    OAuthAccount.provider_user_id == google_user_info['googleId']
                )
            )
            account = result.scalar_one_or_none()
            if account:
                result = await session.execute(select(User).where(User.id == account.user_id))
                user = result.scalar_one_or_none()
            else:
                # Check by email
                result = await session.execute(
                    select(User).where(User.email == sanitize_email(google_user_info['email']))
                )
                existing_by_email = result.scalar_one_or_none()
                if existing_by_email:
                    user = existing_by_email
                else:
                    is_new_user = True
                    username = await self._generate_unique_username(google_user_info, session)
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
                    session.add(user)
                    await session.flush()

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
                user.username = await self._generate_unique_username(google_user_info, session)

            # Add OAuth account if not exists
            if user.id:
                result = await session.execute(
                    select(OAuthAccount).where(
                        OAuthAccount.provider == 'google',
                        OAuthAccount.provider_user_id == google_user_info['googleId']
                    )
                )
                if not result.scalar_one_or_none():
                    session.add(OAuthAccount(
                        user_id=user.id, provider='google',
                        provider_user_id=google_user_info['googleId'],
                        email=user.email, email_verified=user.email_verified
                    ))

            await session.commit()
            await session.refresh(user)

        logger.info(f'Google OAuth login completed for user {user.id}')

        tokens = await jwt_service.generate_tokens(
            user.id, user.email, user.username, device_info, ip_address,
            role=user.role or 'USER', provider=user.provider or 'google'
        )

        return {
            'user': to_safe_user(user),
            'tokens': tokens,
            'isNewUser': is_new_user,
        }

    async def refresh_tokens(self, refresh_token):
        """Refresh tokens."""
        return await jwt_service.refresh_tokens(refresh_token)

    async def logout(self, refresh_token):
        """Logout user."""
        await jwt_service.revoke_session(refresh_token)

    async def logout_all(self, user_id):
        """Logout from all devices."""
        await jwt_service.revoke_all_user_sessions(user_id)

    async def get_current_user(self, user_id):
        """Get current user."""
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(User).where(User.id == user_id))
            user = result.scalar_one_or_none()
            if not user:
                raise NotFoundError('User not found', ErrorCode.USER_NOT_FOUND)
            if not getattr(user, 'is_active', True):
                raise ConflictError('User account is inactive', ErrorCode.CONFLICT)
            return to_safe_user(user)

    async def get_sessions(self, user_id):
        """Return active sessions for a user."""
        from app.models import Session
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Session).where(Session.user_id == user_id).order_by(Session.created_at.desc())
            )
            sessions = result.scalars().all()
            return [{
                'id': s.id,
                'deviceInfo': s.device_info,
                'ipAddress': s.ip_address,
                'createdAt': s.created_at.isoformat() if s.created_at else None,
                'expiresAt': s.expires_at.isoformat() if s.expires_at else None,
                'revokedAt': s.revoked_at.isoformat() if s.revoked_at else None,
                'isRevoked': bool(s.revoked_at),
            } for s in sessions]

    async def revoke_session(self, session_id, user_id):
        """Revoke a specific session for a user."""
        from app.models import Session
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Session).where(Session.id == session_id, Session.user_id == user_id)
            )
            s = result.scalar_one_or_none()
            if not s:
                raise NotFoundError('Session not found', ErrorCode.NOT_FOUND)
            if not s.revoked_at:
                s.revoked_at = datetime.utcnow()
                await session.commit()
            return {'id': s.id}

    async def _generate_unique_username(self, google_user_info, session):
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
            result = await session.execute(select(User).where(User.username == username))
            existing = result.scalar_one_or_none()
            if not existing:
                return username
            attempt += 1
            random_num = random.randint(0, 9999)
            username = f'{base_name}{random_num}'

        fallback = f'u{google_user_info["googleId"][:15]}'
        return sanitize_username(fallback)


auth_service = AuthService()
