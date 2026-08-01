from enum import Enum


class ErrorCode(str, Enum):
    """Error codes for the application."""
    # General
    INTERNAL_ERROR = 'INTERNAL_ERROR'
    NOT_FOUND = 'NOT_FOUND'
    FORBIDDEN = 'FORBIDDEN'
    UNAUTHORIZED = 'UNAUTHORIZED'
    BAD_REQUEST = 'BAD_REQUEST'
    CONFLICT = 'CONFLICT'
    VALIDATION_ERROR = 'VALIDATION_ERROR'
    RATE_LIMIT_EXCEEDED = 'RATE_LIMIT_EXCEEDED'
    SERVICE_UNAVAILABLE = 'SERVICE_UNAVAILABLE'

    # Auth
    INVALID_TOKEN = 'INVALID_TOKEN'
    TOKEN_EXPIRED = 'TOKEN_EXPIRED'
    REFRESH_TOKEN_INVALID = 'REFRESH_TOKEN_INVALID'
    REFRESH_TOKEN_EXPIRED = 'REFRESH_TOKEN_EXPIRED'
    OAUTH_ERROR = 'OAUTH_ERROR'
    OAUTH_INVALID_TOKEN = 'OAUTH_INVALID_TOKEN'

    # Users
    USER_NOT_FOUND = 'USER_NOT_FOUND'
    USERNAME_TAKEN = 'USERNAME_TAKEN'
    USERNAME_INVALID = 'USERNAME_INVALID'

    # Friends
    FRIEND_REQUEST_EXISTS = 'FRIEND_REQUEST_EXISTS'
    ALREADY_FRIENDS = 'ALREADY_FRIENDS'
    CANNOT_FRIEND_SELF = 'CANNOT_FRIEND_SELF'
    USER_BLOCKED = 'USER_BLOCKED'
    FRIEND_REQUEST_NOT_FOUND = 'FRIEND_REQUEST_NOT_FOUND'
    NOT_FRIENDS = 'NOT_FRIENDS'

    # Conversations
    CONVERSATION_NOT_FOUND = 'CONVERSATION_NOT_FOUND'
    NOT_CONVERSATION_MEMBER = 'NOT_CONVERSATION_MEMBER'
    CONVERSATION_EXISTS = 'CONVERSATION_EXISTS'

    # Messages
    MESSAGE_NOT_FOUND = 'MESSAGE_NOT_FOUND'
    CANNOT_EDIT_MESSAGE = 'CANNOT_EDIT_MESSAGE'
    CANNOT_DELETE_MESSAGE = 'CANNOT_DELETE_MESSAGE'
    DUPLICATE_MESSAGE = 'DUPLICATE_MESSAGE'

    # Socket
    SOCKET_AUTH_FAILED = 'SOCKET_AUTH_FAILED'
    SOCKET_CONNECTION_FAILED = 'SOCKET_CONNECTION_FAILED'

    # Database
    DATABASE_ERROR = 'DATABASE_ERROR'
    DATABASE_CONNECTION_ERROR = 'DATABASE_CONNECTION_ERROR'

    # Redis
    REDIS_ERROR = 'REDIS_ERROR'
    REDIS_CONNECTION_ERROR = 'REDIS_CONNECTION_ERROR'


class AppError(Exception):
    """Base application error."""

    def __init__(self, message, status_code=500, code=ErrorCode.INTERNAL_ERROR,
                 details=None, is_operational=True):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details
        self.is_operational = is_operational

    def to_dict(self):
        result = {
            'success': False,
            'error': {
                'code': self.code.value,
                'message': self.message,
            }
        }
        if self.details:
            result['error']['details'] = self.details
        return result


class ValidationError(AppError):
    def __init__(self, message='Validation failed', details=None):
        super().__init__(message, 400, ErrorCode.VALIDATION_ERROR, details)


class UnauthorizedError(AppError):
    def __init__(self, message='Unauthorized', code=ErrorCode.UNAUTHORIZED):
        super().__init__(message, 401, code)


class ForbiddenError(AppError):
    def __init__(self, message='Forbidden'):
        super().__init__(message, 403, ErrorCode.FORBIDDEN)


class NotFoundError(AppError):
    def __init__(self, message='Resource not found', code=ErrorCode.NOT_FOUND):
        super().__init__(message, 404, code)


class ConflictError(AppError):
    def __init__(self, message='Conflict', code=ErrorCode.CONFLICT):
        super().__init__(message, 409, code)


class BadRequestError(AppError):
    def __init__(self, message='Bad request', code=ErrorCode.BAD_REQUEST):
        super().__init__(message, 400, code)


class RateLimitError(AppError):
    def __init__(self, message='Rate limit exceeded'):
        super().__init__(message, 429, ErrorCode.RATE_LIMIT_EXCEEDED)


class ServiceUnavailableError(AppError):
    def __init__(self, message='Service unavailable', code=ErrorCode.SERVICE_UNAVAILABLE):
        super().__init__(message, 503, code)


class DatabaseError(AppError):
    def __init__(self, message='Database error', details=None):
        super().__init__(message, 500, ErrorCode.DATABASE_ERROR, details, False)


class RedisError(AppError):
    def __init__(self, message='Redis error'):
        super().__init__(message, 500, ErrorCode.REDIS_ERROR, None, False)


class OAuthError(AppError):
    def __init__(self, message='OAuth authentication failed', code=ErrorCode.OAUTH_ERROR):
        super().__init__(message, 401, code)