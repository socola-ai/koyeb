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
