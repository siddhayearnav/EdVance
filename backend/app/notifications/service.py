import uuid

from sqlalchemy.orm import Session

from app.mail.service import queue_email
from app.models import Notification, User
from app.models.enums import RoleName


def notify(
    db: Session,
    user_id: uuid.UUID,
    title: str,
    message: str,
    *,
    category: str = "info",
    link: str | None = None,
    application_id: uuid.UUID | None = None,
) -> Notification:
    """Add an in-app notification. Students are also emailed; staff work from their in-app queue."""
    n = Notification(user_id=user_id, title=title, message=message, category=category, link=link, application_id=application_id)
    db.add(n)
    user = db.get(User, user_id)
    if user is not None and user.is_active and user.role_name == RoleName.STUDENT.value:
        queue_email(db, user, title, [message], action=("Open EDVANCE", link) if link else None)
    return n
