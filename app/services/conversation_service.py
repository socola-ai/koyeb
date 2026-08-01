from datetime import datetime
from app.extensions import db
from app.logger import logger
from app.errors import NotFoundError, BadRequestError, ConflictError, ErrorCode
from app.models import Conversation, ConversationMember, Message, User
from app.mappers import to_conversation_with_members


class ConversationService:
    """Conversation service."""

    def create_conversation(self, user_id, conv_type, participant_ids, title=None):
        # Check if private conversation already exists
        if conv_type == 'PRIVATE':
            if len(participant_ids) != 1:
                raise BadRequestError('Private conversation requires exactly one participant')
            other_user_id = participant_ids[0]
            existing = self._find_private_conversation(user_id, other_user_id)
            if existing:
                return to_conversation_with_members(existing)

        all_participants = list(set([user_id] + participant_ids))

        conversation = Conversation(
            type=conv_type,
            title=title,
        )
        db.session.add(conversation)
        db.session.flush()

        for participant_id in all_participants:
            user = User.query.filter_by(id=participant_id).first()
            if not user:
                raise NotFoundError(f'User {participant_id} not found', ErrorCode.USER_NOT_FOUND)

            role = 'OWNER' if participant_id == user_id else 'MEMBER'
            member = ConversationMember(
                conversationId=conversation.id,
                userId=participant_id,
                role=role,
            )
            db.session.add(member)

        db.session.commit()
        logger.info(f'Conversation created: {conversation.id}')
        return to_conversation_with_members(conversation)

    def get_conversation(self, conversation_id, user_id):
        conversation = Conversation.query.filter_by(id=conversation_id).first()
        if not conversation:
            raise NotFoundError('Conversation not found', ErrorCode.CONVERSATION_NOT_FOUND)

        member = ConversationMember.query.filter_by(
            conversationId=conversation_id, userId=user_id
        ).first()
        if not member:
            raise BadRequestError('Not a conversation member', ErrorCode.NOT_CONVERSATION_MEMBER)

        return to_conversation_with_members(conversation)

    def get_user_conversations(self, user_id, limit=20, cursor=None):
        query = Conversation.query.join(ConversationMember).filter(
            ConversationMember.userId == user_id
        )
        if cursor:
            query = query.filter(Conversation.id > cursor)
        conversations = query.order_by(Conversation.updatedAt.desc()).limit(limit + 1).all()
        has_more = len(conversations) > limit
        result = conversations[:limit] if has_more else conversations
        next_cursor = result[-1].id if has_more and result else None
        return {
            'conversations': [to_conversation_with_members(c) for c in result],
            'nextCursor': next_cursor,
            'hasMore': has_more,
        }

    def mark_as_read(self, conversation_id, user_id, message_id=None):
        member = ConversationMember.query.filter_by(
            conversationId=conversation_id, userId=user_id
        ).first()
        if not member:
            raise BadRequestError('Not a conversation member', ErrorCode.NOT_CONVERSATION_MEMBER)

        member.lastReadAt = datetime.utcnow()
        member.unreadCount = 0
        if message_id:
            member.lastReadMessageId = message_id
        db.session.commit()

    def _find_private_conversation(self, user_id, other_user_id):
        user_convs = ConversationMember.query.filter_by(userId=user_id).all()
        other_convs = ConversationMember.query.filter_by(userId=other_user_id).all()

        user_conv_ids = {m.conversationId for m in user_convs}
        other_conv_ids = {m.conversationId for m in other_convs}

        common = user_conv_ids & other_conv_ids
        for conv_id in common:
            conv = Conversation.query.filter_by(id=conv_id, type='PRIVATE').first()
            if conv:
                return conv
        return None


conversation_service = ConversationService()