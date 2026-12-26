"""Running on a serverless host (Vercel): configuration, work done inside the request, storage and first start."""
import time
import uuid
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import func, select, text

from app import release as release_module
from app.auth import router as auth_router
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal, engine
from app.core.storage import StorageError, VercelBlobStorage, _Cipher
from app.mail import sender
from app.models import EmailOutbox, Role, User
from tests.conftest import CLEAN_DOCS, create_application, new_client, register_student, upload

SERVERLESS = dict(serverless=True, qc_execution_mode="inline", storage_backend="vercel_blob", max_upload_mb=4)


def test_serverless_configuration(monkeypatch):
    monkeypatch.delenv("APP_BASE_URL")
    prod = dict(SERVERLESS, _env_file=None, environment="production", cookie_secure=True, email_backend="off",
                storage_encryption_key=Fernet.generate_key().decode())
    s = Settings(**prod, vercel_project_production_url="edvance.vercel.app")
    assert s.app_base_url == "https://edvance.vercel.app"
    assert Settings(**prod, vercel_project_production_url="x.vercel.app", app_base_url="https://loans.example").app_base_url == "https://loans.example"
    for bad in (dict(qc_execution_mode="celery"), dict(storage_backend="local"), dict(max_upload_mb=10)):
        with pytest.raises(ValidationError, match="Unsupported serverless configuration"):
            Settings(**{**prod, **bad}, app_base_url="https://loans.example")
    with pytest.raises(ValidationError, match="QC_EXECUTION_MODE must be 'celery'"):  # unchanged everywhere else
        Settings(**{**prod, "serverless": False}, app_base_url="https://loans.example")


@pytest.mark.parametrize("given", ["postgres://u:p@h/db?sslmode=require", "postgresql://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"])
def test_hosted_database_addresses_are_accepted(given):
    assert Settings(database_url=given).database_url == "postgresql+psycopg://u:p@h/db?sslmode=require"


@pytest.fixture
def fake_blob(monkeypatch):
    from vercel import blob
    from vercel.blob import sync

    files = {}

    class Result:
        def __init__(self, body):
            self.body = body

    def put(key, data, *, access, content_type):
        assert access == "private"
        files[key] = data

    def get(key, *, access):
        assert access == "private"
        if key not in files:
            raise blob.BlobNotFoundError()
        return Result(files[key])

    def head(key):
        if key not in files:
            raise blob.BlobNotFoundError()

    monkeypatch.setattr(sync, "put_blob", put)
    monkeypatch.setattr(sync, "get_blob", get)
    monkeypatch.setattr(sync, "head_blob", head)
    monkeypatch.setattr(sync, "delete_blob", lambda key: files.pop(key, None))
    return files


def test_vercel_blob_storage(fake_blob, monkeypatch):
    from cryptography.fernet import Fernet
    from vercel import blob
    from vercel.blob import sync

    storage = VercelBlobStorage(_Cipher(Fernet.generate_key().decode()))
    storage.save("a/b.pdf", b"hello")
    assert fake_blob["a/b.pdf"] != b"hello"  # encrypted before it leaves the API
    assert storage.load("a/b.pdf") == b"hello" and storage.exists("a/b.pdf")
    storage.delete("a/b.pdf")
    assert not storage.exists("a/b.pdf")
    with pytest.raises(StorageError, match="not found"):
        storage.load("a/b.pdf")

    def refuse(*a, **k):
        raise blob.BlobAccessError("no access")

    monkeypatch.setattr(sync, "head_blob", refuse)
    with pytest.raises(StorageError):  # an outage must not look like a missing file
        storage.exists("a/b.pdf")


def test_slow_quality_check_stops_in_time_and_can_be_continued(client, monkeypatch):
    from app.quality_check import service

    register_student(client)
    app = create_application(client)
    for filename, declared in CLEAN_DOCS[:3]:
        assert upload(client, app["id"], "clean", filename, declared).status_code == 201
    monkeypatch.setattr(get_settings(), "serverless", True)
    read, original = [], service.process_document
    monkeypatch.setattr(service, "process_document", lambda *a, **k: (read.append(1), original(*a, **k))[1])
    ticks = iter([0, 1, 10_000])  # start, first document, second document
    monkeypatch.setattr(service, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    assert client.post(f"/api/applications/{app['id']}/submit").json()["status"] == "MANUAL_REVIEW"
    assert len(read) == 1

    monkeypatch.undo()
    monkeypatch.setattr(service, "process_document", lambda *a, **k: (read.append(1), original(*a, **k))[1])
    with SessionLocal() as db:
        service.enqueue_quality_check(db, uuid.UUID(app["id"]), triggered_by=None, reason="manual_rerun")
    assert len(read) == 3  # the document that was already read is not read again


def _outbox():
    with SessionLocal() as db:
        return db.scalars(select(EmailOutbox)).all()


def test_password_reset_email_is_sent_before_the_response(client, monkeypatch):
    register_student(client)
    monkeypatch.setattr(get_settings(), "serverless", True)
    monkeypatch.setattr(auth_router, "RESET_REQUEST_SECONDS", 1)
    took = []
    for email in ("student@example.com", "nobody@example.com"):
        start = time.monotonic()
        assert new_client().post("/api/auth/forgot-password", json={"email": email}).status_code == 202
        took.append(time.monotonic() - start)
    assert [m.status for m in _outbox()] == ["sent"]
    assert min(took) >= 1 and abs(took[0] - took[1]) < 0.5  # timing does not show which address has an account


def test_reset_request_survives_a_failing_mail_step(client, monkeypatch):
    def broken(*a):
        raise RuntimeError("mail server down")

    monkeypatch.setattr(get_settings(), "serverless", True)
    monkeypatch.setattr(auth_router, "RESET_REQUEST_SECONDS", 0.2)
    monkeypatch.setattr(sender, "deliver_pending", broken)
    assert client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 202


def test_release_prepares_an_empty_database_once(monkeypatch):
    engine.dispose()
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    try:
        monkeypatch.delenv("SEED_ADMIN_PASSWORD")
        with pytest.raises(SystemExit, match="SEED_ADMIN_PASSWORD"):
            release_module.release()
        monkeypatch.setenv("SEED_ADMIN_PASSWORD", "Staff-pass-123")
        release_module.release()  # carries on after the failed first start
        release_module.release()
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(Role)) == 3
            assert db.scalar(select(func.count()).select_from(User)) == 3
    finally:
        monkeypatch.undo()
        engine.dispose()


def test_upload_limit_and_unused_queue_are_reported(client):
    from tests.conftest import login

    admin = login(client, "admin@edvance-demo.in")
    assert admin.get("/api/catalog/upload-limit").json() == {"max_mb": get_settings().max_upload_mb}
    health = admin.get("/api/admin/system/health").json()
    assert health["redis"] == health["workers"] == {"status": "not_used"}
