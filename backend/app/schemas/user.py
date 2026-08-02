"""User schemas."""
from datetime import datetime

from pydantic import BaseModel, Field, field_validator
import re


class UserResponse(BaseModel):
    """Safe user response (no sensitive data)."""
    id: str
    google_id: str = Field(alias="googleId")
    email: str
    username: str
    display_name: str = Field(alias="displayName")
    avatar: str | None = None
    bio: str | None = None
    is_online: bool = Field(default=False, alias="isOnline")
    last_seen: datetime | None = Field(default=None, alias="lastSeen")
    last_login: datetime | None = Field(default=None, alias="lastLogin")
    created_at: datetime | None = Field(default=None, alias="createdAt")
    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    model_config = {"populate_by_name": True, "from_attributes": True}


class UpdateProfileRequest(BaseModel):
    """Update profile request."""
    display_name: str | None = Field(None, min_length=1, max_length=50, alias="displayName")
    username: str | None = None
    avatar: str | None = None
    bio: str | None = Field(None, max_length=500)
    model_config = {"populate_by_name": True}

    @field_validator("username")
    @classmethod
    def validate_username(cls, v):
        if v is None:
            return v
        if len(v) < 3 or len(v) > 20:
            raise ValueError("Username must be 3-20 characters")
        if not re.match(r"^[a-z0-9_]+$", v):
            raise ValueError("Username must contain only lowercase letters, numbers, and underscores")
        return v


class SearchUsersRequest(BaseModel):
    """Search users request."""
    query: str = Field(..., min_length=1, max_length=100)
    limit: int = Field(20, ge=1, le=50)
    cursor: str | None = None


class UsernameCheckResponse(BaseModel):
    """Username availability check response."""
    available: bool
    username: str
