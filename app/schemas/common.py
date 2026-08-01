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
