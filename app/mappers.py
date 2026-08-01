import json
from app.models import User, Message, Conversation, ConversationMember, FriendRequest, Friendship, Attachment, ReadReceipt, Notification


def to_safe_user(user):
    """Convert User model to safe user dict."""
    return {
        'id': user.id,
        'googleId': user.googleId,
        'email': user.email,
        'username': user.username,
        'displayName': user.displayName,
        'avatar': user.avatar,
        'bio': user.bio,
        'isOnline': user.isOnline,
        'lastSeen': user.lastSeen.isoformat() if user.lastSeen else None,
        'lastLogin': user.lastLogin.isoformat() if user.lastLogin else None,
        'createdAt': user.createdAt.isoformat() if user.createdAt else None,
        'updatedAt': user.updatedAt.isoformat() if user.updatedAt else None,
    }


def to_message_with_relations(message):
    """Convert Message model to dict with relations."""
    return {
        'id': message.id,
        'conversationId': message.conversationId,
        'senderId': message.senderId,
        'content': message.content,
        'type': message.type,
        'replyToId': message.replyToId,
        'editedAt': message.editedAt.isoformat() if message.editedAt else None,
        'deletedAt': message.deletedAt.isoformat() if message.deletedAt else None,
        'isEdited': message.isEdited,
        'isDeleted': message.isDeleted,
        'deliveredAt': message.deliveredAt.isoformat() if message.deliveredAt else None,
        'seenAt': message.seenAt.isoformat() if message.seenAt else None,
        'createdAt': message.createdAt.isoformat() if message.createdAt else None,
        'updatedAt': message.updatedAt.isoformat() if message.updatedAt else None,
        'sender': to_safe_user(message.sender) if message.sender else None,
        'replyTo': to_message_with_relations(message.replyTo) if message.replyTo else None,
        'attachments': [{
            'id': a.id,
            'url': a.url,
            'mimeType': a.mimeType,
            'fileName': a.fileName,
            'fileSize': a.fileSize,
            'width': a.width,
            'height': a.height,
        } for a in (message.attachments or [])],
        'readReceipts': [{
            'id': r.id,
            'userId': r.userId,
            'readAt': r.readAt.isoformat() if r.readAt else None,
        } for r in (message.readReceipts or [])],
    }


def to_conversation_with_members(conversation):
    """Convert Conversation model to dict with members."""
    return {
        'id': conversation.id,
        'type': conversation.type,
        'title': conversation.title,
        'lastMessageId': conversation.lastMessageId,
        'lastMessage': conversation.lastMessage,
        'lastMessageTime': conversation.lastMessageTime.isoformat() if conversation.lastMessageTime else None,
        'lastMessageSenderId': conversation.lastMessageSenderId,
        'createdAt': conversation.createdAt.isoformat() if conversation.createdAt else None,
        'updatedAt': conversation.updatedAt.isoformat() if conversation.updatedAt else None,
        'members': [{
            'id': m.id,
            'userId': m.userId,
            'role': m.role,
            'joinedAt': m.joinedAt.isoformat() if m.joinedAt else None,
            'lastReadAt': m.lastReadAt.isoformat() if m.lastReadAt else None,
            'unreadCount': m.unreadCount,
            'user': to_safe_user(m.user) if m.user else None,
        } for m in (conversation.members or [])],
    }


def to_friend_request_with_users(request):
    """Convert FriendRequest model to dict with users."""
    return {
        'id': request.id,
        'senderId': request.senderId,
        'receiverId': request.receiverId,
        'status': request.status,
        'message': request.message,
        'createdAt': request.createdAt.isoformat() if request.createdAt else None,
        'updatedAt': request.updatedAt.isoformat() if request.updatedAt else None,
        'sender': to_safe_user(request.sender) if request.sender else None,
        'receiver': to_safe_user(request.receiver) if request.receiver else None,
    }


def to_friendship_with_user(friendship):
    """Convert Friendship model to dict with user."""
    return {
        'id': friendship.id,
        'initiatorId': friendship.initiatorId,
        'receiverId': friendship.receiverId,
        'createdAt': friendship.createdAt.isoformat() if friendship.createdAt else None,
        'initiator': to_safe_user(friendship.initiator) if friendship.initiator else None,
        'receiver': to_safe_user(friendship.receiver) if friendship.receiver else None,
    }


def to_safe_notification(notification):
    """Convert Notification model to safe dict."""
    return {
        'id': notification.id,
        'userId': notification.userId,
        'type': notification.type,
        'title': notification.title,
        'body': notification.body,
        'data': json.loads(notification.data) if notification.data else None,
        'isRead': notification.isRead,
        'createdAt': notification.createdAt.isoformat() if notification.createdAt else None,
    }