import json
from app.extensions import db
from app.logger import logger
from app.errors import NotFoundError
from app.models import Notification
from app.mappers import to_safe_notification


class NotificationService:
    """Notification service."""

    def create(self, user_id, notif_type, title, body, data=None):
        notification = Notification(
            userId=user_id,
            type=notif_type,
            title=title,
            body=body,
            data=json.dumps(data) if data else None,
        )
        db.session.add(notification)
        db.session.commit()
        logger.info(f'Notification created: {notification.id} for user {user_id}')
        return to_safe_notification(notification)

    def get_user_notifications(self, user_id, limit=20, cursor=None, unread_only=False):
        query = Notification.query.filter_by(userId=user_id)
        if unread_only:
            query = query.filter_by(isRead=False)
        if cursor:
            query = query.filter(Notification.id < cursor)
        notifications = query.order_by(Notification.createdAt.desc()).limit(limit + 1).all()
        has_more = len(notifications) > limit
        result = notifications[:limit] if has_more else notifications
        next_cursor = result[-1].id if has_more and result else None
        return {
            'notifications': [to_safe_notification(n) for n in result],
            'nextCursor': next_cursor,
            'hasMore': has_more,
        }

    def mark_as_read(self, user_id, notification_id):
        notification = Notification.query.filter_by(id=notification_id).first()
        if not notification or notification.userId != user_id:
            raise NotFoundError('Notification not found')
        notification.isRead = True
        db.session.commit()

    def mark_all_as_read(self, user_id):
        notifications = Notification.query.filter_by(userId=user_id, isRead=False).all()
        for n in notifications:
            n.isRead = True
        db.session.commit()

    def get_unread_count(self, user_id):
        return Notification.query.filter_by(userId=user_id, isRead=False).count()


notification_service = NotificationService()