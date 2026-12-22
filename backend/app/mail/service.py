"""Outgoing email.

`queue_email` adds a message to the outbox in the caller's transaction, so nothing is sent for a
change that was rolled back and a slow mail server never holds up a request. `deliver_pending`
sends what is due and retries failures; the API process runs it in the background (see sender.py).
"""
import logging
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import EmailOutbox, User
from app.models.base import utcnow

logger = logging.getLogger("edvance.mail")

MAX_ATTEMPTS = 6
SMTP_TIMEOUT_SECONDS = 15
FOOTER = "This is an automated message from EDVANCE. Please do not reply."


def queue_email(
    db: Session,
    user: User,
    subject: str,
    paragraphs: list[str],
    *,
    action: tuple[str, str] | None = None,
    expires_at: datetime | None = None,
) -> None:
    """Queue a message. `action` is a (label, path) button, where path is a page in the web app."""
    settings = get_settings()
    if settings.email_backend == "off":
        return
    greeting = f"Hello {user.full_name},"
    text = [greeting, *paragraphs]
    html = [f"<p>{escape(p)}</p>" for p in text]
    if action:
        label, url = action[0], settings.app_base_url + action[1]
        text.append(f"{label}: {url}")
        html.append(f'<p><a href="{escape(url)}" style="display:inline-block;padding:12px 20px;border-radius:8px;background:#1f2937;color:#ffffff;text-decoration:none">{escape(label)}</a></p>')
        html.append(f'<p style="font-size:13px;color:#6b7280">Or open this address: {escape(url)}</p>')
    text.append(FOOTER)
    html.append(f'<p style="font-size:13px;color:#6b7280">{escape(FOOTER)}</p>')
    body = f'<div style="max-width:560px;margin:0 auto;font-family:Arial,sans-serif;font-size:16px;line-height:1.5;color:#111827">{"".join(html)}</div>'
    db.add(EmailOutbox(user_id=user.id, to_address=user.email, subject=" ".join(subject.split())[:200], body_text="\n\n".join(text), body_html=body, expires_at=expires_at))


def _send(row: EmailOutbox) -> None:
    settings = get_settings()
    if settings.email_backend == "console":
        logger.info("Email not sent (EMAIL_BACKEND=console). To: %s | Subject: %s\n%s", row.to_address, row.subject, row.body_text)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.email_from, row.to_address, row.subject
    msg["Message-ID"] = f"<{row.id}@edvance>"  # the same on a retry, so mail apps can spot a repeat
    msg.set_content(row.body_text)
    msg.add_alternative(row.body_html, subtype="html")
    tls = ssl.create_default_context()
    if settings.smtp_security == "ssl":
        smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS, context=tls)
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS)
    with smtp:
        if settings.smtp_security == "starttls":
            smtp.starttls(context=tls)
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(msg)


def _finish(row: EmailOutbox, status: str) -> None:
    row.status, row.body_text, row.body_html = status, "", ""


def deliver_pending(limit: int = 50) -> int:
    """Send due messages and return how many were sent. Safe to run in several processes at once."""
    if get_settings().email_backend == "off":
        return 0
    sent = 0
    for _ in range(limit):
        with SessionLocal() as db:
            now = utcnow()
            row = db.scalar(
                select(EmailOutbox)
                .where(EmailOutbox.status == "pending", EmailOutbox.next_attempt_at <= now)
                .order_by(EmailOutbox.next_attempt_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if row is None:
                break
            if row.expires_at and row.expires_at <= now:
                _finish(row, "expired")
                db.commit()
                continue
            row.attempts += 1
            try:
                _send(row)
            except Exception as exc:  # any failure: keep the message and try again later
                row.last_error = f"{type(exc).__name__}: {exc}"[:500]
                logger.warning("Email %s failed (attempt %d of %d): %s", row.id, row.attempts, MAX_ATTEMPTS, row.last_error)
                if row.attempts >= MAX_ATTEMPTS:
                    _finish(row, "failed")
                else:
                    row.next_attempt_at = utcnow() + timedelta(minutes=2 ** (row.attempts - 1))
            else:
                _finish(row, "sent")
                row.sent_at, row.last_error = utcnow(), None
                sent += 1
            db.commit()
    return sent
