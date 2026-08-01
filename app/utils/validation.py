import re
import uuid as uuid_module
from pydantic import BaseModel, Field, validator, ValidationError
from typing import Optional, List


def is_valid_uuid(value):
    """Check if a string is a valid UUID."""
    try:
        uuid_module.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


class GoogleAuthSchema(BaseModel):
    idToken: str = Field(..., min_length=1)


class RefreshTokenSchema(BaseModel):
    refreshToken: str = Field(..., min_length=1)


class UpdateProfileSchema(BaseModel):
    displayName: Optional[str] = Field(None, min_length=1, max_length=50)
    username: Optional[str] = None
    avatar: Optional[str] = None
    bio: Optional[str] = Field(None, max_length=500)

    @validator('username')
    def validate_username(cls, v):
        if v is None:
            return v
        if len(v) < 3 or len(v) > 20:
            raise ValueError('Username must be 3-20 characters')
        if not re.match(r'^[a-z0-9_]+$', v):
            raise ValueError('Username must contain only lowercase letters, numbers, and underscores')
        return v


class SearchUsersSchema(BaseModel):
    query: str = Field(..., min_length=1, max_length=100)
    limit: int = Field(20, ge=1, le=50)
    cursor: Optional[str] = None


class SendFriendRequestSchema(BaseModel):
    receiverId: str
    message: Optional[str] = Field(None, max_length=500)


class FriendRequestActionSchema(BaseModel):
    requestId: str


class BlockUserSchema(BaseModel):
    userId: str


class CreateConversationSchema(BaseModel):
    type: str  # 'PRIVATE' or 'GROUP'
    participantIds: List[str]
    title: Optional[str] = Field(None, max_length=100)

    @validator('type')
    def validate_type(cls, v):
        if v not in ('PRIVATE', 'GROUP'):
            raise ValueError('Type must be PRIVATE or GROUP')
        return v

    @validator('participantIds')
    def validate_participants(cls, v):
        if len(v) < 1:
            raise ValueError('At least one participant is required')
        if len(v) > 50:
            raise ValueError('Too many participants')
        return v


class SendMessageSchema(BaseModel):
    conversationId: str
    content: str = Field(..., min_length=1, max_length=10000)
    type: str = 'TEXT'
    replyToId: Optional[str] = None
    attachments: Optional[List[dict]] = None

    @validator('type')
    def validate_type(cls, v):
        if v not in ('TEXT', 'IMAGE', 'GIF', 'FILE', 'EMOJI'):
            raise ValueError('Invalid message type')
        return v

    @validator('attachments')
    def validate_attachments(cls, v):
        if v and len(v) > 10:
            raise ValueError('Maximum 10 attachments per message')
        return v


class EditMessageSchema(BaseModel):
    messageId: str
    content: str = Field(..., min_length=1, max_length=10000)


class NotificationQuerySchema(BaseModel):
    limit: int = Field(20, ge=1, le=50)
    cursor: Optional[str] = None
    unreadOnly: bool = False


class PaginationSchema(BaseModel):
    limit: int = Field(20, ge=1, le=100)
    cursor: Optional[str] = None