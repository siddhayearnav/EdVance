import uuid

from sqlalchemy.orm import Session

from app.models import Notification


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
    n = Notification(user_id=user_id, title=title, message=message, category=category, link=link, application_id=application_id)
    db.add(n)
    return n
