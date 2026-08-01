import secrets as secrets_module
from google.oauth2 import id_token
from google.auth.transport import requests
from google_auth_oauthlib.flow import Flow
from app.config import config
from app.logger import logger
from app.errors import OAuthError, ErrorCode
from app.services.redis_service import redis_service


def _normalize_issuer(issuer: str | None) -> str | None:
    if not issuer:
        return None
    return issuer.rstrip('/')


class GoogleAuthService:
    """Google OAuth service for authentication."""

    def __init__(self):
        self.client_id = config.GOOGLE_CLIENT_ID
        self.client_secret = config.GOOGLE_CLIENT_SECRET
        self.redirect_url = config.GOOGLE_REDIRECT_URI or config.GOOGLE_OAUTH_REDIRECT_URL
        self.issuer = _normalize_issuer(getattr(config, 'GOOGLE_ISSUER', 'https://accounts.google.com'))
        self.allowed_domains = [domain.lower() for domain in getattr(config, 'GOOGLE_ALLOWED_DOMAINS', [])]

    def _build_flow(self):
        """Build a Google OAuth flow with consistent configuration."""
        return Flow.from_client_config(
            {
                'web': {
                    'client_id': self.client_id,
                    'client_secret': self.client_secret,
                    'auth_uri': 'https://accounts.google.com/o/oauth2/auth',
                    'token_uri': 'https://oauth2.googleapis.com/token',
                    'redirect_uris': [self.redirect_url],
                }
            },
            scopes=[
                'openid',
                'https://www.googleapis.com/auth/userinfo.profile',
                'https://www.googleapis.com/auth/userinfo.email',
            ],
        )

    async def generate_state(self) -> str:
        """Generate and store a CSRF state token in Redis."""
        state = secrets_module.token_urlsafe(32)
        await redis_service.cache_set(f'oauth:state:{state}', '1', 600)
        return state

    async def verify_state(self, state: str) -> bool:
        """Verify a CSRF state token from Redis (single-use)."""
        if not state:
            return False
        cached = await redis_service.cache_get(f'oauth:state:{state}')
        if cached is not None:
            await redis_service.cache_delete(f'oauth:state:{state}')
            return True
        return False

    def verify_id_token(self, id_token_str):
        """Verify a Google ID token and return user info."""
        try:
            payload = id_token.verify_oauth2_token(
                id_token_str,
                requests.Request(),
                self.client_id,
                clock_skew_in_seconds=60,
            )

            if not payload.get('sub'):
                raise OAuthError('Google ID is missing from token', ErrorCode.OAUTH_INVALID_TOKEN)
            if not payload.get('email'):
                raise OAuthError('Email is missing from Google token', ErrorCode.OAUTH_INVALID_TOKEN)
            if not payload.get('email_verified'):
                raise OAuthError('Google account email is not verified', ErrorCode.OAUTH_INVALID_TOKEN)
            if self.issuer and _normalize_issuer(payload.get('iss')) != self.issuer:
                raise OAuthError('Google token issuer is invalid', ErrorCode.OAUTH_INVALID_TOKEN)
            if self.client_id and payload.get('aud') != self.client_id:
                raise OAuthError('Google token audience is invalid', ErrorCode.OAUTH_INVALID_TOKEN)
            if payload.get('exp') is not None and int(payload['exp']) < int(__import__('time').time()):
                raise OAuthError('Google token is expired', ErrorCode.OAUTH_INVALID_TOKEN)

            email_domain = payload['email'].split('@', 1)[1].lower() if '@' in payload['email'] else ''
            if self.allowed_domains and email_domain not in self.allowed_domains:
                raise OAuthError('Google email domain is not allowed', ErrorCode.OAUTH_INVALID_TOKEN)

            user_info = {
                'googleId': payload['sub'],
                'email': payload['email'].lower(),
                'emailVerified': bool(payload.get('email_verified', False)),
                'displayName': payload.get('name', payload['email'].split('@')[0]),
                'firstName': payload.get('given_name'),
                'lastName': payload.get('family_name'),
                'avatar': payload.get('picture'),
                'locale': payload.get('locale'),
                'provider': 'google',
            }

            logger.info(f'Google ID token verified for {user_info["email"]}')
            return user_info

        except OAuthError:
            raise
        except Exception as e:
            logger.error(f'Failed to verify Google ID token: {e}')
            raise OAuthError('Failed to verify Google ID token', ErrorCode.OAUTH_INVALID_TOKEN)

    def get_auth_url(self, state):
        """Generate Google OAuth URL with CSRF state."""
        flow = self._build_flow()
        flow.redirect_uri = self.redirect_url
        auth_url, _ = flow.authorization_url(
            access_type='offline',
            state=state,
            prompt='select_account',
        )
        return auth_url

    def get_user_info_from_code(self, code):
        """Exchange authorization code for user info."""
        try:
            flow = self._build_flow()
            flow.redirect_uri = self.redirect_url
            flow.fetch_token(code=code)
            credentials = flow.credentials

            if not credentials.id_token:
                raise OAuthError('No ID token returned from Google', ErrorCode.OAUTH_ERROR)

            return self.verify_id_token(credentials.id_token)
        except OAuthError:
            raise
        except Exception as e:
            logger.error(f'Failed to exchange code for tokens: {e}')
            raise OAuthError('Failed to exchange authorization code', ErrorCode.OAUTH_ERROR)


google_auth_service = GoogleAuthService()