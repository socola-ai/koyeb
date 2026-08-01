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
