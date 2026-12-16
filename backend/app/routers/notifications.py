from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_
from sqlalchemy.exc import IntegrityError
from app.auth_dependencies import DB, require_roles
from app.models import Notification, NotificationRead, User
from app.services.scheduling import utc

router = APIRouter(prefix='/api/notifications', tags=['Notifications'])
Staff = Annotated[User, Depends(require_roles('admin', 'doctor', 'caregiver'))]


def joined(user_id):
    return and_(NotificationRead.notification_id == Notification.id, NotificationRead.user_id == user_id)


@router.get('')
def listing(db: DB, staff: Staff, unread_only: bool = False, offset: Annotated[int, Query(ge=0)] = 0,
            limit: Annotated[int, Query(ge=1, le=100)] = 30):
    base = select(Notification, NotificationRead.read_at).outerjoin(NotificationRead, joined(staff.id)).where(Notification.resolved_at.is_(None))
    unread_count = db.scalar(select(func.count()).select_from(base.where(NotificationRead.user_id.is_(None)).subquery()))
    if unread_only:
        base = base.where(NotificationRead.user_id.is_(None))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.execute(base.order_by(Notification.created_at.desc(), Notification.id.desc()).offset(offset).limit(limit))
    return {'unread_count': unread_count, 'total': total, 'items': [dict(id=n.id, kind=n.kind, title=n.title,
        message=n.message, target=n.target, schedule_day=n.schedule_day, resident_id=n.resident_id,
        created_at=utc(n.created_at).isoformat(), read_at=utc(read_at).isoformat() if read_at else None) for n, read_at in rows]}


@router.post('/{notification_id}/read')
def mark_read(notification_id: int, db: DB, staff: Staff):
    n = db.get(Notification, notification_id)
    if not n:
        raise HTTPException(404, 'Notification not found')
    key = (notification_id, staff.id)
    if db.get(NotificationRead, key) is None:
        db.add(NotificationRead(notification_id=notification_id, user_id=staff.id, read_at=datetime.now(timezone.utc)))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(NotificationRead, key) is None:
                raise
    return {'read': True}
