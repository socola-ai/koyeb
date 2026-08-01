from datetime import datetime
from app.extensions import db
from app.logger import logger
from app.errors import NotFoundError, BadRequestError, ErrorCode
from app.models import Message, Conversation, ConversationMember, Attachment, ReadReceipt
from app.mappers import to_message_with_relations
from app.utils.sanitize import sanitize_message_content, sanitize_url
from app.services.upload_service import upload_service

MAX_ATTACHMENTS_PER_MESSAGE = 10


def _sanitize_attachments(attachments):
    """Validate and sanitize attachment entries. Returns a clean list of dicts."""
    if not attachments:
        return []

    clean = []
    for att in attachments[:MAX_ATTACHMENTS_PER_MESSAGE]:
        if not isinstance(att, dict):
            continue
        url = sanitize_url(att.get('url', ''))
        if not url or not url.startswith('http'):
            continue

        mime_type = str(att.get('mimeType', 'application/octet-stream'))[:255]

        file_name_raw = str(att.get('fileName', '') or '')
        if not file_name_raw:
            file_name_raw = url.split('/')[-1].split('?')[0][:255]

        try:
            file_size = int(att.get('fileSize') or 0)
        except (TypeError, ValueError):
            file_size = 0

        clean.append({
            'url': url,
            'mimeType': mime_type,
            'fileName': file_name_raw[:255],
            'fileSize': file_size if file_size > 0 else None,
            'width': att.get('width'),
            'height': att.get('height'),
            'provider': att.get('provider'),
            'providerAccountId': att.get('providerAccountId'),
            'providerAssetId': att.get('providerAssetId'),
            'checksum': att.get('checksum'),
        })
    return clean


def _resolve_message_type(msg_type, content, attachments):
    """Auto-detect the message type when the client sent TEXT with media links."""
    if msg_type and msg_type != 'TEXT':
        return msg_type

    if attachments:
        first_mime = (attachments[0].get('mimeType') or '').lower()
        if first_mime.startswith('video/'):
            return 'VIDEO'
        if first_mime.startswith('image/'):
            return 'GIF' if first_mime == 'image/gif' else 'IMAGE'
        return 'FILE'

    detected = upload_service.detect_media_in_content(content or '')
    if detected['hasGifs']:
        return 'GIF'
    if detected['hasImages']:
        return 'IMAGE'
    if detected['hasVideos']:
        return 'VIDEO'
    return 'TEXT'


class MessageService:
    """Message service."""

    def send_message(self, user_id, conversation_id, content, msg_type='TEXT',
                     reply_to_id=None, attachments=None):
        # Check conversation membership
        member = ConversationMember.query.filter_by(
            conversationId=conversation_id, userId=user_id
        ).first()
        if not member:
            raise BadRequestError('Not a conversation member', ErrorCode.NOT_CONVERSATION_MEMBER)

        # Validate reply target belongs to the same conversation
        if reply_to_id:
            reply = Message.query.filter_by(id=reply_to_id).first()
            if not reply or reply.conversationId != conversation_id:
                raise BadRequestError('Reply message not found in this conversation', ErrorCode.MESSAGE_NOT_FOUND)

        # Sanitize content
        sanitized_content = sanitize_message_content(content or '')

        # Sanitize attachments
        clean_attachments = _sanitize_attachments(attachments)
        if len(clean_attachments) > MAX_ATTACHMENTS_PER_MESSAGE:
            raise BadRequestError('Maximum 10 attachments per message', ErrorCode.BAD_REQUEST)

        # Auto-resolve type based on attachments/media links
        resolved_type = _resolve_message_type(msg_type, sanitized_content, clean_attachments)

        # Content must not be empty for display
        if not sanitized_content and clean_attachments:
            sanitized_content = clean_attachments[0].get('fileName') or '[Attachment]'

        message = Message(
            conversationId=conversation_id,
            senderId=user_id,
            content=sanitized_content,
            type=resolved_type,
            replyToId=reply_to_id,
        )
        db.session.add(message)
        db.session.flush()

        # Add attachments
        for att in clean_attachments:
            attachment = Attachment(
                messageId=message.id,
                userId=user_id,
                url=att['url'],
                mimeType=att['mimeType'],
                fileName=att.get('fileName'),
                fileSize=att.get('fileSize'),
                width=att.get('width'),
                height=att.get('height'),
                provider=att.get('provider'),
                providerAccountId=att.get('providerAccountId'),
                providerAssetId=att.get('providerAssetId'),
                checksum=att.get('checksum'),
            )
            db.session.add(attachment)

        # Update conversation last message
        conversation = Conversation.query.filter_by(id=conversation_id).first()
        if conversation:
            conversation.lastMessageId = message.id
            conversation.lastMessage = sanitized_content[:200]
            conversation.lastMessageTime = datetime.utcnow()
            conversation.lastMessageSenderId = user_id
            conversation.updatedAt = datetime.utcnow()

        # Increment unread count for other members
        other_members = ConversationMember.query.filter(
            ConversationMember.conversationId == conversation_id,
            ConversationMember.userId != user_id
        ).all()
        for m in other_members:
            m.unreadCount = (m.unreadCount or 0) + 1

        db.session.commit()

        logger.info(f'Message sent: {message.id} in conversation {conversation_id}')
        return to_message_with_relations(message)

    def edit_message(self, message_id, user_id, content):
        message = Message.query.filter_by(id=message_id).first()
        if not message:
            raise NotFoundError('Message not found', ErrorCode.MESSAGE_NOT_FOUND)

        if message.senderId != user_id:
            raise BadRequestError('Cannot edit this message', ErrorCode.CANNOT_EDIT_MESSAGE)

        if message.isDeleted:
            raise BadRequestError('Cannot edit deleted message', ErrorCode.CANNOT_EDIT_MESSAGE)

        message.content = sanitize_message_content(content)
        message.isEdited = True
        message.editedAt = datetime.utcnow()
        db.session.commit()

        logger.info(f'Message edited: {message_id}')
        return to_message_with_relations(message)

    def delete_message(self, message_id, user_id):
        message = Message.query.filter_by(id=message_id).first()
        if not message:
            raise NotFoundError('Message not found', ErrorCode.MESSAGE_NOT_FOUND)

        if message.senderId != user_id:
            raise BadRequestError('Cannot delete this message', ErrorCode.CANNOT_DELETE_MESSAGE)

        message.isDeleted = True
        message.deletedAt = datetime.utcnow()
        message.content = '[Message deleted]'
        db.session.commit()

        logger.info(f'Message deleted: {message_id}')
        return to_message_with_relations(message)

    def get_messages(self, conversation_id, user_id, limit=50, cursor=None):
        # Check conversation membership
        member = ConversationMember.query.filter_by(
            conversationId=conversation_id, userId=user_id
        ).first()
        if not member:
            raise BadRequestError('Not a conversation member', ErrorCode.NOT_CONVERSATION_MEMBER)

        query = Message.query.filter_by(conversationId=conversation_id)
        if cursor:
            query = query.filter(Message.id < cursor)
        messages = query.order_by(Message.createdAt.desc()).limit(limit + 1).all()
        has_more = len(messages) > limit
        result = messages[:limit] if has_more else messages
        next_cursor = result[-1].id if has_more and result else None
        return {
            'messages': [to_message_with_relations(m) for m in reversed(result)],
            'nextCursor': next_cursor,
            'hasMore': has_more,
        }

    def mark_as_read(self, conversation_id, message_id, user_id):
        # Check if read receipt already exists
        existing = ReadReceipt.query.filter_by(
            messageId=message_id, userId=user_id
        ).first()
        if existing:
            return

        read_receipt = ReadReceipt(
            messageId=message_id,
            userId=user_id,
        )
        db.session.add(read_receipt)

        # Update conversation member unread count
        member = ConversationMember.query.filter_by(
            conversationId=conversation_id, userId=user_id
        ).first()
        if member:
            member.unreadCount = 0
            member.lastReadAt = datetime.utcnow()
            member.lastReadMessageId = message_id

        db.session.commit()


message_service = MessageService()
