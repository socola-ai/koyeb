"""
SQLAlchemy 2.x models optimized for Neon PostgreSQL.

Key optimizations:
- UUID primary keys (String(36) for compatibility with existing data)
- Comprehensive indexes on all foreign keys and query columns
- Proper cascade rules (CASCADE for children, SET NULL for optional refs)
- lazy='selectin' on frequently accessed relationships to avoid N+1
- server_default for timestamps (PostgreSQL-native)
- Check constraints for data integrity
"""

import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Text, Boolean, DateTime, Integer, ForeignKey,
    UniqueConstraint, Index, CheckConstraint, func,
)
from app.extensions import db, Base


def generate_uuid():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = 'users'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    google_id = Column('googleId', String(255), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(255), unique=True, nullable=False, index=True)
    display_name = Column('displayName', String(255), nullable=False)
    avatar = Column(String(2048))
    bio = Column(Text)
    provider = Column(String(50), default='google', server_default='google')
    provider_user_id = Column('providerUserId', String(255), index=True)
    email_verified = Column('emailVerified', Boolean, default=False, server_default='false')
    is_active = Column('isActive', Boolean, default=True, server_default='true')
    role = Column(String(20), default='USER', server_default='USER')
    token_version = Column('tokenVersion', Integer, default=0, server_default='0')
    is_online = Column('isOnline', Boolean, default=False, server_default='false')
    last_seen = Column('lastSeen', DateTime, default=datetime.utcnow)
    last_login = Column('lastLogin', DateTime, default=datetime.utcnow)
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())
    updated_at = Column('updatedAt', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now())

    @property
    def googleId(self):
        return self.google_id

    @googleId.setter
    def googleId(self, value):
        self.google_id = value

    @property
    def displayName(self):
        return self.display_name

    @displayName.setter
    def displayName(self, value):
        self.display_name = value

    @property
    def avatarUrl(self):
        return self.avatar

    @avatarUrl.setter
    def avatarUrl(self, value):
        self.avatar = value

    @property
    def isOnline(self):
        return self.is_online

    @isOnline.setter
    def isOnline(self, value):
        self.is_online = value

    @property
    def lastSeen(self):
        return self.last_seen

    @lastSeen.setter
    def lastSeen(self, value):
        self.last_seen = value

    @property
    def lastLogin(self):
        return self.last_login

    @lastLogin.setter
    def lastLogin(self, value):
        self.last_login = value

    @property
    def createdAt(self):
        return self.created_at

    @createdAt.setter
    def createdAt(self, value):
        self.created_at = value

    @property
    def updatedAt(self):
        return self.updated_at

    @updatedAt.setter
    def updatedAt(self, value):
        self.updated_at = value

    # Relationships — selectin loading for frequently accessed relations
    sent_friend_requests = db.relationship(
        'FriendRequest', foreign_keys='FriendRequest.sender_id',
        backref='sender', cascade='all, delete-orphan', lazy='selectin',
    )
    received_friend_requests = db.relationship(
        'FriendRequest', foreign_keys='FriendRequest.receiver_id',
        backref='receiver', cascade='all, delete-orphan', lazy='selectin',
    )
    friendships_initiated = db.relationship(
        'Friendship', foreign_keys='Friendship.initiator_id',
        backref='initiator', cascade='all, delete-orphan', lazy='selectin',
    )
    friendships_received = db.relationship(
        'Friendship', foreign_keys='Friendship.receiver_id',
        backref='receiver', cascade='all, delete-orphan', lazy='selectin',
    )
    conversations = db.relationship(
        'ConversationMember', backref='user',
        cascade='all, delete-orphan', lazy='selectin',
    )
    messages = db.relationship(
        'Message', backref='sender',
        cascade='all, delete-orphan', lazy='noload',
    )
    attachments = db.relationship(
        'Attachment', backref='user',
        cascade='all, delete-orphan', lazy='noload',
    )
    read_receipts = db.relationship(
        'ReadReceipt', backref='user',
        cascade='all, delete-orphan', lazy='noload',
    )
    blocked_users = db.relationship(
        'BlockedUser', foreign_keys='BlockedUser.blocker_id',
        backref='blocker', cascade='all, delete-orphan', lazy='selectin',
    )
    blocked_by = db.relationship(
        'BlockedUser', foreign_keys='BlockedUser.blocked_id',
        backref='blocked', cascade='all, delete-orphan', lazy='selectin',
    )
    sessions = db.relationship(
        'Session', backref='user',
        cascade='all, delete-orphan', lazy='noload',
    )
    notifications = db.relationship(
        'Notification', backref='user',
        cascade='all, delete-orphan', lazy='noload',
    )


class OAuthAccount(Base):
    __tablename__ = 'oauth_accounts'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column('userId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    provider = Column(String(50), nullable=False)
    provider_user_id = Column('providerUserId', String(255), nullable=False, index=True)
    email = Column(String(255), nullable=False, index=True)
    email_verified = Column('emailVerified', Boolean, default=False, server_default='false')
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())
    updated_at = Column('updatedAt', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now())

    user = db.relationship('User', backref=db.backref('oauth_accounts', lazy='noload'))

    __table_args__ = (
        UniqueConstraint('provider', 'providerUserId', name='uq_oauth_provider_user'),
        Index('idx_oauth_account_user', 'userId'),
    )


class FriendRequest(Base):
    __tablename__ = 'friend_requests'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    sender_id = Column('senderId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    receiver_id = Column('receiverId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    status = Column(String(20), default='PENDING', server_default='PENDING')
    message = Column(Text)
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())
    updated_at = Column('updatedAt', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now())

    __table_args__ = (
        UniqueConstraint('senderId', 'receiverId', name='uq_friend_request_sender_receiver'),
        Index('idx_friend_request_receiver_status', 'receiverId', 'status'),
        Index('idx_friend_request_sender_status', 'senderId', 'status'),
        CheckConstraint("status IN ('PENDING', 'ACCEPTED', 'REJECTED', 'CANCELLED')", name='ck_friend_request_status'),
    )


class Friendship(Base):
    __tablename__ = 'friendships'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    initiator_id = Column('initiatorId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    receiver_id = Column('receiverId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())

    __table_args__ = (
        UniqueConstraint('initiatorId', 'receiverId', name='uq_friendship_initiator_receiver'),
        Index('idx_friendship_receiver', 'receiverId'),
        Index('idx_friendship_initiator', 'initiatorId'),
    )


class BlockedUser(Base):
    __tablename__ = 'blocked_users'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    blocker_id = Column('blockerId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    blocked_id = Column('blockedId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())

    __table_args__ = (
        UniqueConstraint('blockerId', 'blockedId', name='uq_blocked_user_blocker_blocked'),
        Index('idx_blocked_user_blocked', 'blockedId'),
        Index('idx_blocked_user_blocker', 'blockerId'),
    )


class Conversation(Base):
    __tablename__ = 'conversations'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    type = Column(String(20), default='PRIVATE', server_default='PRIVATE')
    title = Column(String(255))
    last_message_id = Column('lastMessageId', String(36), index=True)
    last_message = Column('lastMessage', Text)
    last_message_time = Column('lastMessageTime', DateTime, index=True)
    last_message_sender_id = Column('lastMessageSenderId', String(36))
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())
    updated_at = Column('updatedAt', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now())

    members = db.relationship(
        'ConversationMember', backref='conversation',
        cascade='all, delete-orphan', lazy='selectin',
    )
    messages = db.relationship(
        'Message', backref='conversation',
        cascade='all, delete-orphan', lazy='noload',
    )

    __table_args__ = (
        Index('idx_conversation_type', 'type'),
        Index('idx_conversation_updated', 'updatedAt'),
        CheckConstraint("type IN ('PRIVATE', 'GROUP')", name='ck_conversation_type'),
    )


class ConversationMember(Base):
    __tablename__ = 'conversation_members'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    conversation_id = Column('conversationId', String(36), ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False)
    user_id = Column('userId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    role = Column(String(20), default='MEMBER', server_default='MEMBER')
    joined_at = Column('joinedAt', DateTime, default=datetime.utcnow, server_default=func.now())
    last_read_at = Column('lastReadAt', DateTime)
    last_read_message_id = Column('lastReadMessageId', String(36))
    unread_count = Column('unreadCount', Integer, default=0, server_default='0')

    __table_args__ = (
        UniqueConstraint('conversationId', 'userId', name='uq_conv_member_conv_user'),
        Index('idx_conv_member_user', 'userId'),
        Index('idx_conv_member_conv', 'conversationId'),
        Index('idx_conv_member_conv_unread', 'conversationId', 'unreadCount'),
        CheckConstraint("role IN ('OWNER', 'ADMIN', 'MEMBER')", name='ck_conv_member_role'),
        CheckConstraint("unreadCount >= 0", name='ck_conv_member_unread_nonneg'),
    )


class Message(Base):
    __tablename__ = 'messages'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    conversation_id = Column('conversationId', String(36), ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False)
    sender_id = Column('senderId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    content = Column(Text, nullable=False)
    type = Column(String(20), default='TEXT', server_default='TEXT')
    reply_to_id = Column('replyToId', String(36), ForeignKey('messages.id', ondelete='SET NULL'), index=True)
    edited_at = Column('editedAt', DateTime)
    deleted_at = Column('deletedAt', DateTime)
    is_edited = Column('isEdited', Boolean, default=False, server_default='false')
    is_deleted = Column('isDeleted', Boolean, default=False, server_default='false')
    delivered_at = Column('deliveredAt', DateTime)
    seen_at = Column('seenAt', DateTime)
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())
    updated_at = Column('updatedAt', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now())

    reply_to = db.relationship(
        'Message', remote_side=[id], backref='replies',
        lazy='selectin',
    )
    attachments = db.relationship(
        'Attachment', backref='message',
        cascade='all, delete-orphan', lazy='selectin',
    )
    read_receipts = db.relationship(
        'ReadReceipt', backref='message',
        cascade='all, delete-orphan', lazy='selectin',
    )

    __table_args__ = (
        # Composite index for cursor-based pagination (most common query)
        Index('idx_message_conv_created', 'conversationId', 'createdAt'),
        # Index for sender lookup
        Index('idx_message_sender', 'senderId'),
        # Index for reply lookup
        Index('idx_message_reply', 'replyToId'),
        # Index for global time-based queries
        Index('idx_message_created', 'createdAt'),
        # Index for deleted message filtering
        Index('idx_message_conv_deleted', 'conversationId', 'isDeleted'),
        CheckConstraint("type IN ('TEXT', 'IMAGE', 'VIDEO', 'GIF', 'FILE')", name='ck_message_type'),
    )


class Attachment(Base):
    __tablename__ = 'attachments'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    message_id = Column('messageId', String(36), ForeignKey('messages.id', ondelete='CASCADE'), nullable=False)
    user_id = Column('userId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    url = Column(String(2048), nullable=False)
    mime_type = Column('mimeType', String(255), nullable=False)
    file_name = Column('fileName', String(255))
    file_size = Column('fileSize', Integer)
    width = Column(Integer)
    height = Column(Integer)
    provider = Column(String(50))
    provider_account_id = Column('providerAccountId', String(100))
    provider_asset_id = Column('providerAssetId', String(500))
    checksum = Column(String(128))
    is_deleted = Column('isDeleted', Boolean, default=False, server_default='false')
    deleted_at = Column('deletedAt', DateTime)
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())

    __table_args__ = (
        Index('idx_attachment_message', 'messageId'),
        Index('idx_attachment_user', 'userId'),
        Index('idx_attachment_provider', 'provider'),
        Index('idx_attachment_checksum', 'checksum'),
        # Partial index for URL lookups (only non-null URLs)
        Index('idx_attachment_url', 'url'),
    )


class ReadReceipt(Base):
    __tablename__ = 'read_receipts'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    message_id = Column('messageId', String(36), ForeignKey('messages.id', ondelete='CASCADE'), nullable=False)
    user_id = Column('userId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    read_at = Column('readAt', DateTime, default=datetime.utcnow, server_default=func.now())

    __table_args__ = (
        UniqueConstraint('messageId', 'userId', name='uq_read_receipt_message_user'),
        Index('idx_read_receipt_user', 'userId'),
        Index('idx_read_receipt_message', 'messageId'),
    )


class Session(Base):
    __tablename__ = 'sessions'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column('userId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    refresh_token = Column('refreshToken', String(500), unique=True, nullable=False, index=True)
    device_info = Column('deviceInfo', String(255))
    ip_address = Column('ipAddress', String(45))
    expires_at = Column('expiresAt', DateTime, nullable=False, index=True)
    revoked_at = Column('revokedAt', DateTime)
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())
    updated_at = Column('updatedAt', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now())

    __table_args__ = (
        Index('idx_session_user', 'userId'),
        Index('idx_session_expires', 'expiresAt'),
        Index('idx_session_user_revoked', 'userId', 'revokedAt'),
    )


class Notification(Base):
    __tablename__ = 'notifications'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column('userId', String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    type = Column(String(50), nullable=False)
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    data = Column(Text)
    is_read = Column('isRead', Boolean, default=False, server_default='false')
    created_at = Column('createdAt', DateTime, default=datetime.utcnow, server_default=func.now())

    __table_args__ = (
        # Composite index for "unread notifications for user" query
        Index('idx_notification_user_read', 'userId', 'isRead'),
        Index('idx_notification_created', 'createdAt'),
        Index('idx_notification_user_created', 'userId', 'createdAt'),
    )