from datetime import datetime
from app.extensions import db
from app.logger import logger
from app.errors import NotFoundError, ConflictError, BadRequestError, ErrorCode
from app.models import User, FriendRequest, Friendship, BlockedUser
from app.mappers import to_friend_request_with_users, to_friendship_with_user, to_safe_user


class FriendService:
    """Friend service."""

    def send_friend_request(self, sender_id, receiver_id, message=None):
        if sender_id == receiver_id:
            raise BadRequestError('Cannot send friend request to yourself', ErrorCode.CANNOT_FRIEND_SELF)

        receiver = User.query.filter_by(id=receiver_id).first()
        if not receiver:
            raise NotFoundError('User not found', ErrorCode.USER_NOT_FOUND)

        # Check if blocked
        blocked = BlockedUser.query.filter_by(blockerId=receiver_id, blockedId=sender_id).first()
        if blocked:
            raise BadRequestError('Cannot send friend request', ErrorCode.USER_BLOCKED)

        # Check if already friends
        existing_friendship = Friendship.query.filter(
            db.or_(
                db.and_(Friendship.initiatorId == sender_id, Friendship.receiverId == receiver_id),
                db.and_(Friendship.initiatorId == receiver_id, Friendship.receiverId == sender_id),
            )
        ).first()
        if existing_friendship:
            raise ConflictError('Already friends', ErrorCode.ALREADY_FRIENDS)

        # Check existing request
        existing_request = FriendRequest.query.filter(
            db.or_(
                db.and_(FriendRequest.senderId == sender_id, FriendRequest.receiverId == receiver_id),
                db.and_(FriendRequest.senderId == receiver_id, FriendRequest.receiverId == sender_id),
            )
        ).first()
        if existing_request:
            raise ConflictError('Friend request already exists', ErrorCode.FRIEND_REQUEST_EXISTS)

        friend_request = FriendRequest(
            senderId=sender_id,
            receiverId=receiver_id,
            status='PENDING',
            message=message,
        )
        db.session.add(friend_request)
        db.session.commit()

        logger.info(f'Friend request sent from {sender_id} to {receiver_id}')
        return to_friend_request_with_users(friend_request)

    def accept_friend_request(self, request_id, user_id):
        friend_request = FriendRequest.query.filter_by(id=request_id).first()
        if not friend_request:
            raise NotFoundError('Friend request not found', ErrorCode.FRIEND_REQUEST_NOT_FOUND)

        if friend_request.receiverId != user_id:
            raise BadRequestError('Cannot accept this friend request')

        if friend_request.status != 'PENDING':
            raise BadRequestError('Friend request is no longer pending')

        friend_request.status = 'ACCEPTED'
        friend_request.updatedAt = datetime.utcnow()

        friendship = Friendship(
            initiatorId=friend_request.senderId,
            receiverId=friend_request.receiverId,
        )
        db.session.add(friendship)
        db.session.commit()

        logger.info(f'Friend request {request_id} accepted')
        return to_friend_request_with_users(friend_request)

    def reject_friend_request(self, request_id, user_id):
        friend_request = FriendRequest.query.filter_by(id=request_id).first()
        if not friend_request:
            raise NotFoundError('Friend request not found', ErrorCode.FRIEND_REQUEST_NOT_FOUND)

        if friend_request.receiverId != user_id:
            raise BadRequestError('Cannot reject this friend request')

        friend_request.status = 'REJECTED'
        friend_request.updatedAt = datetime.utcnow()
        db.session.commit()

        logger.info(f'Friend request {request_id} rejected')
        return to_friend_request_with_users(friend_request)

    def cancel_friend_request(self, request_id, user_id):
        friend_request = FriendRequest.query.filter_by(id=request_id).first()
        if not friend_request:
            raise NotFoundError('Friend request not found', ErrorCode.FRIEND_REQUEST_NOT_FOUND)

        if friend_request.senderId != user_id:
            raise BadRequestError('Cannot cancel this friend request')

        friend_request.status = 'CANCELLED'
        friend_request.updatedAt = datetime.utcnow()
        db.session.commit()

        logger.info(f'Friend request {request_id} cancelled')
        return to_friend_request_with_users(friend_request)

    def get_friend_requests(self, user_id, limit=20, cursor=None):
        query = FriendRequest.query.filter_by(receiverId=user_id, status='PENDING')
        if cursor:
            query = query.filter(FriendRequest.id > cursor)
        requests = query.order_by(FriendRequest.createdAt.desc()).limit(limit + 1).all()
        has_more = len(requests) > limit
        result = requests[:limit] if has_more else requests
        next_cursor = result[-1].id if has_more and result else None
        return {
            'requests': [to_friend_request_with_users(r) for r in result],
            'nextCursor': next_cursor,
            'hasMore': has_more,
        }

    def get_sent_friend_requests(self, user_id, limit=20, cursor=None):
        query = FriendRequest.query.filter_by(senderId=user_id, status='PENDING')
        if cursor:
            query = query.filter(FriendRequest.id > cursor)
        requests = query.order_by(FriendRequest.createdAt.desc()).limit(limit + 1).all()
        has_more = len(requests) > limit
        result = requests[:limit] if has_more else requests
        next_cursor = result[-1].id if has_more and result else None
        return {
            'requests': [to_friend_request_with_users(r) for r in result],
            'nextCursor': next_cursor,
            'hasMore': has_more,
        }

    def get_friends(self, user_id, limit=20, cursor=None):
        query = Friendship.query.filter(
            db.or_(Friendship.initiatorId == user_id, Friendship.receiverId == user_id)
        )
        if cursor:
            query = query.filter(Friendship.id > cursor)
        friendships = query.order_by(Friendship.createdAt.desc()).limit(limit + 1).all()
        has_more = len(friendships) > limit
        result = friendships[:limit] if has_more else friendships
        next_cursor = result[-1].id if has_more and result else None
        return {
            'friends': [to_friendship_with_user(f) for f in result],
            'nextCursor': next_cursor,
            'hasMore': has_more,
        }

    def remove_friend(self, user_id, friend_id):
        friendship = Friendship.query.filter(
            db.or_(
                db.and_(Friendship.initiatorId == user_id, Friendship.receiverId == friend_id),
                db.and_(Friendship.initiatorId == friend_id, Friendship.receiverId == user_id),
            )
        ).first()
        if not friendship:
            raise NotFoundError('Friendship not found', ErrorCode.NOT_FRIENDS)
        db.session.delete(friendship)
        db.session.commit()
        logger.info(f'Friendship removed between {user_id} and {friend_id}')

    def block_user(self, blocker_id, blocked_id):
        if blocker_id == blocked_id:
            raise BadRequestError('Cannot block yourself')

        existing = BlockedUser.query.filter_by(blockerId=blocker_id, blockedId=blocked_id).first()
        if existing:
            raise ConflictError('User already blocked')

        blocked = BlockedUser(blockerId=blocker_id, blockedId=blocked_id)
        db.session.add(blocked)
        db.session.commit()
        logger.info(f'User {blocked_id} blocked by {blocker_id}')

    def unblock_user(self, blocker_id, blocked_id):
        blocked = BlockedUser.query.filter_by(blockerId=blocker_id, blockedId=blocked_id).first()
        if not blocked:
            raise NotFoundError('Block not found')
        db.session.delete(blocked)
        db.session.commit()
        logger.info(f'User {blocked_id} unblocked by {blocker_id}')

    def get_blocked_users(self, user_id):
        blocked = BlockedUser.query.filter_by(blockerId=user_id).all()
        return [to_safe_user(b.blocked) for b in blocked]

    def get_mutual_friends(self, user_id, other_user_id):
        """Get mutual friends between two users."""
        user_friendships = Friendship.query.filter(
            db.or_(Friendship.initiatorId == user_id, Friendship.receiverId == user_id)
        ).all()
        user_friend_ids = set()
        for f in user_friendships:
            if f.initiatorId == user_id:
                user_friend_ids.add(f.receiverId)
            else:
                user_friend_ids.add(f.initiatorId)

        other_friendships = Friendship.query.filter(
            db.or_(Friendship.initiatorId == other_user_id, Friendship.receiverId == other_user_id)
        ).all()
        other_friend_ids = set()
        for f in other_friendships:
            if f.initiatorId == other_user_id:
                other_friend_ids.add(f.receiverId)
            else:
                other_friend_ids.add(f.initiatorId)

        mutual_ids = user_friend_ids & other_friend_ids
        users = User.query.filter(User.id.in_(mutual_ids)).all() if mutual_ids else []
        return [to_safe_user(u) for u in users]


friend_service = FriendService()
