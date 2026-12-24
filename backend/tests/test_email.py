"""Email outbox: what gets queued, how it is delivered, and what happens when delivery fails."""
import email
import email.policy
import logging
import socketserver
import threading
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.mail.service import MAX_ATTEMPTS, deliver_pending, queue_email
from app.models import EmailOutbox, User
from app.notifications.service import notify
from tests.conftest import register_student


class _SMTPHandler(socketserver.StreamRequestHandler):
    def handle(self):
        def say(line):
            self.wfile.write(line.encode() + b"\r\n")

        say("220 test")
        while line := self.rfile.readline().decode().strip():
            verb = line.split()[0].upper()
            if verb == "DATA":
                say("354 go")
                raw = b""
                while (chunk := self.rfile.readline()) != b".\r\n":
                    raw += chunk
                self.server.received.append(email.message_from_bytes(raw, policy=email.policy.default))
                say("250 ok")
            elif verb == "QUIT":
                say("221 bye")
                return
            else:
                say("250 ok")


@pytest.fixture
def smtp_server(monkeypatch):
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SMTPHandler)
    server.received = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings = get_settings()
    monkeypatch.setattr(settings, "email_backend", "smtp")
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", server.server_address[1])
    monkeypatch.setattr(settings, "smtp_security", "none")
    monkeypatch.setattr(settings, "email_from", "EDVANCE <no-reply@edvance.example>")
    yield server
    server.shutdown()
    server.server_close()


def _user(db, address="student@example.com"):
    return db.scalar(select(User).where(User.email == address))


def _outbox():
    with SessionLocal() as db:
        return db.scalars(select(EmailOutbox).order_by(EmailOutbox.created_at)).all()


def _notify_student(title="Replacement document requested", message="Please upload a new PAN card: blurred", link="/student/applications/1"):
    with SessionLocal() as db:
        notify(db, _user(db).id, title, message, link=link)
        db.commit()


def test_student_notification_is_emailed_with_a_link_to_the_app(client, smtp_server):
    register_student(client)
    _notify_student(message="Please upload a new PAN card: <b>blurred</b>")
    assert deliver_pending() == 1
    [msg] = smtp_server.received
    assert msg["To"] == "student@example.com" and msg["From"] == "EDVANCE <no-reply@edvance.example>"
    assert msg["Subject"] == "Replacement document requested"
    text, html = msg.get_body(("plain",)).get_content(), msg.get_body(("html",)).get_content()
    assert "Aarav Sharma" in text and "<b>blurred</b>" in text and "http://localhost:3000/student/applications/1" in text
    assert "&lt;b&gt;blurred&lt;/b&gt;" in html and "<b>blurred</b>" not in html  # reviewer text cannot inject markup
    assert deliver_pending() == 0 and len(smtp_server.received) == 1


def test_staff_notifications_stay_in_the_app(client):
    with SessionLocal() as db:
        notify(db, _user(db, "manager@edvance-demo.in").id, "New application assigned", "ED-1")
        db.commit()
    assert _outbox() == []


def test_no_email_when_the_change_is_rolled_back(client):
    register_student(client)
    with SessionLocal() as db:
        notify(db, _user(db).id, "Loan sanctioned", "Good news")
        db.rollback()
    assert _outbox() == []


def test_nothing_is_queued_when_email_is_off(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "email_backend", "off")
    register_student(client)
    _notify_student()
    assert _outbox() == []


def test_console_backend_logs_the_message(client, caplog):
    register_student(client)
    _notify_student()
    with caplog.at_level(logging.INFO, logger="edvance.mail"):
        assert deliver_pending() == 1
    assert "student@example.com" in caplog.text and "http://localhost:3000/student/applications/1" in caplog.text


def test_failed_delivery_is_retried_later_then_given_up(client, smtp_server, monkeypatch):
    register_student(client)
    _notify_student()
    monkeypatch.setattr(get_settings(), "smtp_port", 1)  # nothing listens here
    assert deliver_pending() == 0
    [row] = _outbox()
    assert row.status == "pending" and row.attempts == 1 and row.last_error
    assert row.next_attempt_at > datetime.now(timezone.utc)

    monkeypatch.setattr(get_settings(), "smtp_port", smtp_server.server_address[1])
    assert deliver_pending() == 0  # still backing off
    with SessionLocal() as db:
        db.get(EmailOutbox, row.id).next_attempt_at = datetime.now(timezone.utc)
        db.commit()
    assert deliver_pending() == 1

    _notify_student()
    monkeypatch.setattr(get_settings(), "smtp_port", 1)
    with SessionLocal() as db:
        last = db.scalar(select(EmailOutbox).where(EmailOutbox.status == "pending"))
        last.attempts = MAX_ATTEMPTS - 1
        db.commit()
    deliver_pending()
    assert _outbox()[-1].status == "failed"


def test_body_is_erased_once_sent_and_expired_email_is_not_sent(client, smtp_server):
    register_student(client)
    with SessionLocal() as db:
        queue_email(db, _user(db), "Sent", ["secret link"])
        queue_email(db, _user(db), "Too late", ["secret link"], expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        db.commit()
    assert deliver_pending() == 1
    assert [m["Subject"] for m in smtp_server.received] == ["Sent"]
    assert {r.subject: (r.status, r.body_text, r.body_html) for r in _outbox()} == {"Sent": ("sent", "", ""), "Too late": ("expired", "", "")}


def _settings(**kw):
    return Settings(_env_file=None, secret_key="k" * 40, **kw)


def test_email_settings_are_checked_at_startup(monkeypatch):
    for name in ("EMAIL_BACKEND", "APP_BASE_URL", "ENVIRONMENT", "QC_EXECUTION_MODE"):
        monkeypatch.delenv(name, raising=False)
    assert _settings().email_backend == "console"
    with pytest.raises(ValidationError, match="SMTP_HOST"):
        _settings(email_backend="smtp", email_from="a@b.com")
    with pytest.raises(ValidationError, match="EMAIL_FROM"):
        _settings(email_backend="smtp", smtp_host="smtp.example.com")
    prod = dict(environment="production", cookie_secure=True, cors_origins="https://edvance.example", storage_encryption_key=Fernet.generate_key().decode())
    with pytest.raises(ValidationError, match="EMAIL_BACKEND"):  # would write reset links to the logs
        _settings(**prod, app_base_url="https://edvance.example")
    with pytest.raises(ValidationError, match="APP_BASE_URL"):
        _settings(**prod, email_backend="off", app_base_url="http://edvance.example")
    assert _settings(**prod, email_backend="off", app_base_url="https://edvance.example/").app_base_url == "https://edvance.example"
