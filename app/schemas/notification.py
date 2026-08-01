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
