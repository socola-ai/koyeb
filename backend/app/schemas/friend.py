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
