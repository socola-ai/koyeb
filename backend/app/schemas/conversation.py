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
