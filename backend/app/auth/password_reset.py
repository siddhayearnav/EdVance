"""Self-service password reset for students, using a single-use emailed link.

Staff can record lending decisions, so their passwords are reset by an administrator instead."""
import hashlib
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.mail.service import queue_email
from app.models import PasswordResetToken, User
from app.models.base import utcnow
from app.models.enums import RoleName


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def send_reset_link(email: str) -> None:
    """Email a reset link if the address belongs to an active student. Runs after the response is
    sent, so neither its content nor its timing shows whether the account exists."""
    minutes = get_settings().password_reset_expire_minutes
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is None or not user.is_active or user.role_name != RoleName.STUDENT.value:
            return
        token = secrets.token_urlsafe(32)
        expires_at = utcnow() + timedelta(minutes=minutes)
        db.add(PasswordResetToken(user_id=user.id, token_hash=_hash(token), expires_at=expires_at))
        queue_email(
            db, user, "Reset your password",
            [f"We received a request to reset your EDVANCE password. The link below works once and expires in {minutes} minutes.",
             "If you did not ask for this, you can ignore this email. Your password has not changed."],
            # After "#", so the token never reaches server logs or the Referer header
            action=("Choose a new password", f"/reset-password#token={token}"),
            expires_at=expires_at,
        )
        db.commit()


def claim_token(db: Session, token: str) -> User | None:
    """The user a valid link belongs to, or None. Locks the row so a link cannot be used twice at once."""
    row = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == _hash(token), PasswordResetToken.used_at.is_(None), PasswordResetToken.expires_at > utcnow())
        .with_for_update()
    )
    user = db.get(User, row.user_id) if row else None
    return user if user and user.is_active and user.role_name == RoleName.STUDENT.value else None


def void_reset_links(db: Session, user_id: uuid.UUID) -> None:
    """Call whenever a password changes, by any route."""
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None)).values(used_at=utcnow()))
