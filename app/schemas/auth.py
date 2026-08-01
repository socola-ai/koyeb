"""Authentication schemas."""
from pydantic import BaseModel, Field
from app.schemas.user import UserResponse


class GoogleAuthRequest(BaseModel):
    """Google ID token authentication request."""
    id_token: str = Field(..., min_length=1, alias="idToken")
    model_config = {"populate_by_name": True}


class GoogleCodeRequest(BaseModel):
    """Google OAuth code authentication request."""
    code: str = Field(..., min_length=1)


class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str = Field(..., min_length=1, alias="refreshToken")
    model_config = {"populate_by_name": True}


class LogoutRequest(BaseModel):
    """Logout request."""
    refresh_token: str = Field(..., min_length=1, alias="refreshToken")
    model_config = {"populate_by_name": True}


class TokenResponse(BaseModel):
    """Token response."""
    access_token: str = Field(alias="accessToken")
    refresh_token: str = Field(alias="refreshToken")
    expires_in: int = Field(alias="expiresIn")
    model_config = {"populate_by_name": True}


class AuthResponse(BaseModel):
    """Authentication response with user and tokens."""
    user: UserResponse
    tokens: TokenResponse
    is_new_user: bool = Field(default=False, alias="isNewUser")
    model_config = {"populate_by_name": True}


class GoogleUrlResponse(BaseModel):
    """Google OAuth URL response."""
    url: str
    state: str
