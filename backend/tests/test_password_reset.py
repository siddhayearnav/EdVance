import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import EmailOutbox, PasswordResetToken
from tests.conftest import STAFF_PASSWORD, login, new_client, register_student

EMAIL = "student@example.com"


def _emails(subject):
    with SessionLocal() as db:
        return db.scalars(select(EmailOutbox).where(EmailOutbox.subject == subject).order_by(EmailOutbox.created_at)).all()


def _request_link(email=EMAIL) -> str:
    r = new_client().post("/api/auth/forgot-password", json={"email": email})
    assert r.status_code == 202, r.text
    return re.search(r"http://localhost:3000/reset-password#token=(\S+)", _emails("Reset your password")[-1].body_text).group(1)


def _reset(token, password="NewPass456"):
    return new_client().post("/api/auth/reset-password", json={"token": token, "new_password": password})


def _login_status(password, email=EMAIL):
    return new_client().post("/api/auth/login", json={"email": email, "password": password}).status_code


def test_student_resets_password_with_emailed_link(client):
    register_student(client)
    token = _request_link("STUDENT@example.com")
    assert _reset(token).status_code == 204
    assert client.get("/api/auth/me").status_code == 401  # existing sessions are signed out
    assert _login_status("Student123") == 401
    assert _login_status("NewPass456") == 200
    assert len(_emails("Your password was changed")) == 1


def test_link_works_once_and_voids_other_links(client):
    register_student(client)
    first, second = _request_link(), _request_link()
    assert _reset(second).status_code == 204
    assert _reset(second, "Another789").status_code == 400
    assert _reset(first, "Another789").status_code == 400
    assert _login_status("NewPass456") == 200


def test_expired_unknown_and_weak_password_are_refused(client):
    register_student(client)
    token = _request_link()
    assert _reset(token, "short").status_code == 422
    assert _reset("not-a-real-token").status_code == 400
    with SessionLocal() as db:
        row = db.scalar(select(PasswordResetToken))
        assert token not in row.token_hash  # only a hash is stored
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert _reset(token).status_code == 400
    assert _login_status("Student123") == 200


def test_response_does_not_reveal_who_has_an_account(client):
    register_student(client)
    known = new_client().post("/api/auth/forgot-password", json={"email": EMAIL})
    unknown = new_client().post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    staff = new_client().post("/api/auth/forgot-password", json={"email": "admin@edvance-demo.in"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (staff.status_code, staff.json())
    # Staff accounts are reset by an administrator, never by an emailed link
    assert [e.to_address for e in _emails("Reset your password")] == [EMAIL]


def test_deactivated_student_cannot_reset(client):
    user = register_student(client)
    token = _request_link()
    admin = login(new_client(), "admin@edvance-demo.in")
    assert admin.patch(f"/api/admin/users/{user['id']}", json={"is_active": False}).status_code == 200
    assert _reset(token).status_code == 400
    new_client().post("/api/auth/forgot-password", json={"email": EMAIL})
    assert len(_emails("Reset your password")) == 1


def test_changing_the_password_another_way_voids_the_link(client):
    user = register_student(client)
    token = _request_link()
    assert client.post("/api/auth/change-password", json={"current_password": "Student123", "new_password": "Changed123"}).status_code == 204
    assert _reset(token).status_code == 400
    token = _request_link()
    admin = login(new_client(), "admin@edvance-demo.in", STAFF_PASSWORD)
    assert admin.patch(f"/api/admin/users/{user['id']}", json={"new_password": "ByAdmin123"}).status_code == 200
    assert _reset(token).status_code == 400
    assert _login_status("ByAdmin123") == 200


def test_requests_are_throttled(client):
    register_student(client)
    for _ in range(get_settings().password_reset_max_per_email):
        assert new_client().post("/api/auth/forgot-password", json={"email": EMAIL}).status_code == 202
    assert new_client().post("/api/auth/forgot-password", json={"email": EMAIL}).status_code == 429
    assert new_client().post("/api/auth/forgot-password", json={"email": "other@example.com"}).status_code == 202


def test_reset_lifts_the_failed_sign_in_lock_for_that_account(client):
    register_student(client)
    for _ in range(get_settings().login_max_failures_per_email):
        _login_status("wrong-pass1")
    assert _login_status("Student123") == 429
    assert _reset(_request_link()).status_code == 204
    assert _login_status("NewPass456") == 200


def test_password_longer_than_bcrypt_allows_is_a_validation_error(client):
    r = client.post("/api/auth/register", json={"email": "x@example.com", "password": "a1" * 40, "full_name": "X Y"})
    assert r.status_code == 422
