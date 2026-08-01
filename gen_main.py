#!/usr/bin/env python
"""Generator script that writes all backend foundation files."""
import os
import textwrap

BASE = os.path.dirname(os.path.abspath(__file__))


def wf(relpath, content):
    """Write a file with the given content."""
    fullpath = os.path.join(BASE, relpath)
    os.makedirs(os.path.dirname(fullpath), exist_ok=True)
    with open(fullpath, "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(content).lstrip())
    print(f"OK: {relpath}")


# ============================================================
# SCHEMAS
# ============================================================

wf(r"app\schemas\common.py", '''
"""Common schemas for pagination, standard responses, and errors."""
from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginationParams(BaseModel):
    """Pagination query parameters."""
    limit: int = Field(20, ge=1, le=100)
    cursor: str | None = None


class PaginatedResponse(BaseModel, Generic[T]):
    """Paginated response wrapper."""
    success: bool = True
    data: list[T]
    meta: dict[str, Any] = Field(default_factory=dict)
    message: str | None = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    request_id: str | None = None


class StandardResponse(BaseModel, Generic[T]):
    """Standard API response format."""
    success: bool = True
    message: str | None = None
    data: T | None = None
    error: dict[str, Any] | None = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Standard error response format."""
    success: bool = False
    error: dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    request_id: str | None = None


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    services: dict[str, bool] | None = None
''')

wf(r"app\schemas\user.py", '''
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
''')

wf(r"app\schemas\auth.py", '''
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
''')

wf(r"app\schemas\friend.py", '''
"""Friend schemas."""
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.user import UserResponse


class SendFriendRequest(BaseModel):
    """Send friend request."""
    receiver_id: str = Field(..., alias="receiverId")
    message: str | None = Field(None, max_length=500)
    model_config = {"populate_by_name": True}


class BlockUserRequest(BaseModel):
    """Block user request."""
    user_id: str = Field(..., alias="userId")
    model_config = {"populate_by_name": True}


class FriendRequestResponse(BaseModel):
    """Friend request response."""
    id: str
    sender_id: str = Field(alias="senderId")
    receiver_id: str = Field(alias="receiverId")
    status: str
    message: str | None = None
    created_at: datetime | None = Field(default=None, alias="createdAt")
    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    sender: UserResponse | None = None
    receiver: UserResponse | None = None
    model_config = {"populate_by_name": True, "from_attributes": True}


class FriendshipResponse(BaseModel):
    """Friendship response."""
    id: str
    initiator_id: str = Field(alias="initiatorId")
    receiver_id: str = Field(alias="receiverId")
    created_at: datetime | None = Field(default=None, alias="createdAt")
    initiator: UserResponse | None = None
    receiver: UserResponse | None = None
    model_config = {"populate_by_name": True, "from_attributes": True}
''')

wf(r"app\schemas\conversation.py", '''
"""Conversation schemas."""
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from app.schemas.user import UserResponse


class CreateConversationRequest(BaseModel):
    """Create conversation request."""
    type: str
    participant_ids: list[str] = Field(..., alias="participantIds")
    title: str | None = Field(None, max_length=100)
    model_config = {"populate_by_name": True}

    @field_validator("type")
    @classmethod
    def validate_type(cls, v):
        if v not in ("PRIVATE", "GROUP"):
            raise ValueError("Type must be PRIVATE or GROUP")
        return v

    @field_validator("participant_ids")
    @classmethod
    def validate_participants(cls, v):
        if len(v) < 1:
            raise ValueError("At least one participant is required")
        if len(v) > 50:
            raise ValueError("Too many participants")
        return v


class ConversationMemberResponse(BaseModel):
    """Conversation member response."""
    id: str
    user_id: str = Field(alias="userId")
    role: str
    joined_at: datetime | None = Field(default=None, alias="joinedAt")
    last_read_at: datetime | None = Field(default=None, alias="lastReadAt")
    last_read_message_id: str | None = Field(default=None, alias="lastReadMessageId")
    unread_count: int = Field(default=0, alias="unreadCount")
    user: UserResponse | None = None
    model_config = {"populate_by_name": True, "from_attributes": True}


class ConversationResponse(BaseModel):
    """Conversation response."""
    id: str
    type: str
    title: str | None = None
    last_message_id: str | None = Field(default=None, alias="lastMessageId")
    last_message: str | None = Field(default=None, alias="lastMessage")
    last_message_time: datetime | None = Field(default=None, alias="lastMessageTime")
    last_message_sender_id: str | None = Field(default=None, alias="lastMessageSenderId")
    created_at: datetime | None = Field(default=None, alias="createdAt")
    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    members: list[ConversationMemberResponse] = Field(default_factory=list)
    model_config = {"populate_by_name": True, "from_attributes": True}


class MarkReadRequest(BaseModel):
    """Mark conversation as read request."""
    message_id: str | None = Field(None, alias="messageId")
    model_config = {"populate_by_name": True}
''')

wf(r"app\schemas\message.py", '''
"""Message schemas."""
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from app.schemas.user import UserResponse


class AttachmentSchema(BaseModel):
    """Attachment schema."""
    id: str | None = None
    url: str
    mime_type: str = Field(alias="mimeType")
    file_name: str | None = Field(default=None, alias="fileName")
    file_size: int | None = Field(default=None, alias="fileSize")
    width: int | None = None
    height: int | None = None
    model_config = {"populate_by_name": True}


class ReadReceiptSchema(BaseModel):
    """Read receipt schema."""
    id: str
    user_id: str = Field(alias="userId")
    read_at: datetime | None = Field(default=None, alias="readAt")
    model_config = {"populate_by_name": True}


class SendMessageRequest(BaseModel):
    """Send message request."""
    conversation_id: str = Field(..., alias="conversationId")
    content: str = Field(..., min_length=1, max_length=10000)
    type: str = "TEXT"
    reply_to_id: str | None = Field(default=None, alias="replyToId")
    attachments: list[dict] | None = None
    model_config = {"populate_by_name": True}

    @field_validator("type")
    @classmethod
    def validate_type(cls, v):
        valid_types = ("TEXT", "IMAGE", "GIF", "FILE", "VIDEO", "EMOJI")
        if v not in valid_types:
            raise ValueError(f"Invalid message type. Must be one of: {valid_types}")
        return v

    @field_validator("attachments")
    @classmethod
    def validate_attachments(cls, v):
        if v and len(v) > 10:
            raise ValueError("Maximum 10 attachments per message")
        return v


class EditMessageRequest(BaseModel):
    """Edit message request."""
    content: str = Field(..., min_length=1, max_length=10000)


class MessageResponse(BaseModel):
    """Message response."""
    id: str
    conversation_id: str = Field(alias="conversationId")
    sender_id: str = Field(alias="senderId")
    content: str
    type: str
    reply_to_id: str | None = Field(default=None, alias="replyToId")
    edited_at: datetime | None = Field(default=None, alias="editedAt")
    deleted_at: datetime | None = Field(default=None, alias="deletedAt")
    is_edited: bool = Field(default=False, alias="isEdited")
    is_deleted: bool = Field(default=False, alias="isDeleted")
    delivered_at: datetime | None = Field(default=None, alias="deliveredAt")
    seen_at: datetime | None = Field(default=None, alias="seenAt")
    created_at: datetime | None = Field(default=None, alias="createdAt")
    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    sender: UserResponse | None = None
    reply_to: "MessageResponse | None" = Field(default=None, alias="replyTo")
    attachments: list[AttachmentSchema] = Field(default_factory=list)
    read_receipts: list[ReadReceiptSchema] = Field(default_factory=list, alias="readReceipts")
    model_config = {"populate_by_name": True, "from_attributes": True}


class SeenMessageRequest(BaseModel):
    """Mark message as seen request."""
    conversation_id: str = Field(..., alias="conversationId")
    model_config = {"populate_by_name": True}
''')

wf(r"app\schemas\notification.py", '''
"""Notification schemas."""
from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class NotificationResponse(BaseModel):
    """Notification response."""
    id: str
    user_id: str = Field(alias="userId")
    type: str
    title: str
    body: str
    data: dict[str, Any] | None = None
    is_read: bool = Field(default=False, alias="isRead")
    created_at: datetime | None = Field(default=None, alias="createdAt")
    model_config = {"populate_by_name": True, "from_attributes": True}


class UnreadCountResponse(BaseModel):
    """Unread count response."""
    count: int
''')

wf(r"app\schemas\__init__.py", '''
"""Pydantic v2 schemas for request/response validation."""
from app.schemas.user import UserResponse, UpdateProfileRequest, SearchUsersRequest
from app.schemas.auth import GoogleAuthRequest, GoogleCodeRequest, RefreshTokenRequest, TokenResponse, AuthResponse
from app.schemas.friend import SendFriendRequest, BlockUserRequest, FriendRequestResponse, FriendshipResponse
from app.schemas.conversation import CreateConversationRequest, ConversationResponse
from app.schemas.message import SendMessageRequest, EditMessageRequest, MessageResponse, AttachmentSchema
from app.schemas.notification import NotificationResponse
from app.schemas.common import PaginationParams, PaginatedResponse, StandardResponse, ErrorResponse

__all__ = [
    "UserResponse", "UpdateProfileRequest", "SearchUsersRequest",
    "GoogleAuthRequest", "GoogleCodeRequest", "RefreshTokenRequest", "TokenResponse", "AuthResponse",
    "SendFriendRequest", "BlockUserRequest", "FriendRequestResponse", "FriendshipResponse",
    "CreateConversationRequest", "ConversationResponse",
    "SendMessageRequest", "EditMessageRequest", "MessageResponse", "AttachmentSchema",
    "NotificationResponse",
    "PaginationParams", "PaginatedResponse", "StandardResponse", "ErrorResponse",
]
''')

print("\n=== Schemas done ===")