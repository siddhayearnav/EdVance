import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.applications.serializers import row
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.errors import NotFound
from app.models import Notification, User

router = APIRouter(prefix="/notifications", tags=["notifications"])
FIELDS = ["id", "title", "message", "category", "link", "application_id", "is_read", "created_at"]


@router.get("")
def list_notifications(unread_only: bool = False, limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    items = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)))
    return {"items": [row(n, FIELDS) for n in items], "unread": unread}


@router.post("/{notification_id}/read", status_code=204)
def mark_read(notification_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise NotFound("Notification not found")
    n.is_read = True
    db.commit()
    return Response(status_code=204)


@router.post("/read-all", status_code=204)
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)).values(is_read=True))
    db.commit()
    return Response(status_code=204)
