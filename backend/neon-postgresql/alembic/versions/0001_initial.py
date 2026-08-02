"""Initial schema for Neon PostgreSQL

Revision ID: 0001_initial
Revises:
Create Date: 2026-08-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('users',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('googleId', sa.String(255), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('username', sa.String(255), nullable=False),
        sa.Column('displayName', sa.String(255), nullable=False),
        sa.Column('avatar', sa.String(2048)),
        sa.Column('bio', sa.Text),
        sa.Column('isOnline', sa.Boolean, server_default='false'),
        sa.Column('lastSeen', sa.DateTime),
        sa.Column('lastLogin', sa.DateTime),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updatedAt', sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index('ix_users_googleId', 'users', ['googleId'], unique=True)
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
    op.create_index('ix_users_username', 'users', ['username'], unique=True)

    op.create_table('friend_requests',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('senderId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('receiverId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('status', sa.String(20), server_default='PENDING'),
        sa.Column('message', sa.Text),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updatedAt', sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint('senderId', 'receiverId', name='uq_friend_request_sender_receiver'),
        sa.CheckConstraint("status IN ('PENDING', 'ACCEPTED', 'REJECTED', 'CANCELLED')", name='ck_friend_request_status'),
    )
    op.create_index('idx_friend_request_receiver_status', 'friend_requests', ['receiverId', 'status'])
    op.create_index('idx_friend_request_sender_status', 'friend_requests', ['senderId', 'status'])

    op.create_table('friendships',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('initiatorId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('receiverId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint('initiatorId', 'receiverId', name='uq_friendship_initiator_receiver'),
    )
    op.create_index('idx_friendship_receiver', 'friendships', ['receiverId'])
    op.create_index('idx_friendship_initiator', 'friendships', ['initiatorId'])

    op.create_table('blocked_users',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('blockerId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('blockedId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint('blockerId', 'blockedId', name='uq_blocked_user_blocker_blocked'),
    )
    op.create_index('idx_blocked_user_blocked', 'blocked_users', ['blockedId'])
    op.create_index('idx_blocked_user_blocker', 'blocked_users', ['blockerId'])

    op.create_table('conversations',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('type', sa.String(20), server_default='PRIVATE'),
        sa.Column('title', sa.String(255)),
        sa.Column('lastMessageId', sa.String(36)),
        sa.Column('lastMessage', sa.Text),
        sa.Column('lastMessageTime', sa.DateTime),
        sa.Column('lastMessageSenderId', sa.String(36)),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updatedAt', sa.DateTime, server_default=sa.func.now()),
        sa.CheckConstraint("type IN ('PRIVATE', 'GROUP')", name='ck_conversation_type'),
    )
    op.create_index('idx_conversation_type', 'conversations', ['type'])
    op.create_index('idx_conversation_updated', 'conversations', ['updatedAt'])

    op.create_table('conversation_members',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('conversationId', sa.String(36), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('userId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', sa.String(20), server_default='MEMBER'),
        sa.Column('joinedAt', sa.DateTime, server_default=sa.func.now()),
        sa.Column('lastReadAt', sa.DateTime),
        sa.Column('lastReadMessageId', sa.String(36)),
        sa.Column('unreadCount', sa.Integer, server_default='0'),
        sa.UniqueConstraint('conversationId', 'userId', name='uq_conv_member_conv_user'),
        sa.CheckConstraint("role IN ('OWNER', 'ADMIN', 'MEMBER')", name='ck_conv_member_role'),
        sa.CheckConstraint("unreadCount >= 0", name='ck_conv_member_unread_nonneg'),
    )
    op.create_index('idx_conv_member_user', 'conversation_members', ['userId'])
    op.create_index('idx_conv_member_conv', 'conversation_members', ['conversationId'])
    op.create_index('idx_conv_member_conv_unread', 'conversation_members', ['conversationId', 'unreadCount'])

    op.create_table('messages',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('conversationId', sa.String(36), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('senderId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('content', sa.Text, nullable=False),
        sa.Column('type', sa.String(20), server_default='TEXT'),
        sa.Column('replyToId', sa.String(36), sa.ForeignKey('messages.id', ondelete='SET NULL')),
        sa.Column('editedAt', sa.DateTime),
        sa.Column('deletedAt', sa.DateTime),
        sa.Column('isEdited', sa.Boolean, server_default='false'),
        sa.Column('isDeleted', sa.Boolean, server_default='false'),
        sa.Column('deliveredAt', sa.DateTime),
        sa.Column('seenAt', sa.DateTime),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updatedAt', sa.DateTime, server_default=sa.func.now()),
        sa.CheckConstraint("type IN ('TEXT', 'IMAGE', 'VIDEO', 'GIF', 'FILE')", name='ck_message_type'),
    )
    op.create_index('idx_message_conv_created', 'messages', ['conversationId', 'createdAt'])
    op.create_index('idx_message_sender', 'messages', ['senderId'])
    op.create_index('idx_message_reply', 'messages', ['replyToId'])
    op.create_index('idx_message_created', 'messages', ['createdAt'])
    op.create_index('idx_message_conv_deleted', 'messages', ['conversationId', 'isDeleted'])

    op.create_table('attachments',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('messageId', sa.String(36), sa.ForeignKey('messages.id', ondelete='CASCADE'), nullable=False),
        sa.Column('userId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('url', sa.String(2048), nullable=False),
        sa.Column('mimeType', sa.String(255), nullable=False),
        sa.Column('fileName', sa.String(255)),
        sa.Column('fileSize', sa.Integer),
        sa.Column('width', sa.Integer),
        sa.Column('height', sa.Integer),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index('idx_attachment_message', 'attachments', ['messageId'])
    op.create_index('idx_attachment_user', 'attachments', ['userId'])
    op.create_index('idx_attachment_url', 'attachments', ['url'])

    op.create_table('read_receipts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('messageId', sa.String(36), sa.ForeignKey('messages.id', ondelete='CASCADE'), nullable=False),
        sa.Column('userId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('readAt', sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint('messageId', 'userId', name='uq_read_receipt_message_user'),
    )
    op.create_index('idx_read_receipt_user', 'read_receipts', ['userId'])
    op.create_index('idx_read_receipt_message', 'read_receipts', ['messageId'])

    op.create_table('sessions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('userId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('refreshToken', sa.String(500), nullable=False),
        sa.Column('deviceInfo', sa.String(255)),
        sa.Column('ipAddress', sa.String(45)),
        sa.Column('expiresAt', sa.DateTime, nullable=False),
        sa.Column('revokedAt', sa.DateTime),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updatedAt', sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index('ix_sessions_refreshToken', 'sessions', ['refreshToken'], unique=True)
    op.create_index('idx_session_user', 'sessions', ['userId'])
    op.create_index('idx_session_expires', 'sessions', ['expiresAt'])
    op.create_index('idx_session_user_revoked', 'sessions', ['userId', 'revokedAt'])

    op.create_table('notifications',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('userId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('body', sa.Text, nullable=False),
        sa.Column('data', sa.Text),
        sa.Column('isRead', sa.Boolean, server_default='false'),
        sa.Column('createdAt', sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index('idx_notification_user_read', 'notifications', ['userId', 'isRead'])
    op.create_index('idx_notification_created', 'notifications', ['createdAt'])
    op.create_index('idx_notification_user_created', 'notifications', ['userId', 'createdAt'])


def downgrade() -> None:
    op.drop_table('notifications')
    op.drop_table('sessions')
    op.drop_table('read_receipts')
    op.drop_table('attachments')
    op.drop_table('messages')
    op.drop_table('conversation_members')
    op.drop_table('conversations')
    op.drop_table('blocked_users')
    op.drop_table('friendships')
    op.drop_table('friend_requests')
    op.drop_table('users')
