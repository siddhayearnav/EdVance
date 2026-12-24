"""Regression tests for the faults found in the December 2026 audit."""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import (
    Application,
    ApplicationAssignment,
    AuditLog,
    Disbursement,
    LoanManager,
    LoanSanction,
    QualityCheckReport,
    User,
)
from tests.conftest import STAFF_PASSWORD, create_application, login, new_client, register_student, upload

SENIOR = "manager@edvance-demo.in"  # can record decisions
OFFICER = "officer@edvance-demo.in"  # cannot


def _user_id(email: str) -> uuid.UUID:
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.email == email))


def _manager(email: str) -> LoanManager:
    with SessionLocal() as db:
        return db.scalar(select(LoanManager).join(User, User.id == LoanManager.user_id).where(User.email == email))


def _set_status(app_id: str, status: str, *, assign_to: str | None = None) -> None:
    with SessionLocal() as db:
        app = db.get(Application, uuid.UUID(app_id))
        app.status = status
        if assign_to:
            db.add(ApplicationAssignment(application_id=app.id, manager_id=_manager(assign_to).id, note="test"))
        db.commit()


def _draft_with_doc(client) -> dict:
    register_student(client)
    app = create_application(client)
    assert upload(client, app["id"], "clean", "pan_card.png", "pan_card").status_code == 201
    return app


# ---------------------------------------------------------------- 1. stuck PROCESSING


def _make_stuck(app_id: str, minutes_ago: int) -> str:
    with SessionLocal() as db:
        app = db.get(Application, uuid.UUID(app_id))
        app.status, app.qc_status, app.submission_count = "PROCESSING", "PROCESSING", 1
        started = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        rep = QualityCheckReport(application_id=app.id, run_number=1, status="PROCESSING", is_current=True, trigger_reason="submission",
                                 stage_status={"ingestion": "ok"}, summary={}, queued_at=started, started_at=started)
        db.add(rep)
        db.add(ApplicationAssignment(application_id=app.id, manager_id=_manager(SENIOR).id, note="test"))
        db.commit()
        return str(rep.id)


def test_stale_processing_run_can_be_restarted(client):
    app = _draft_with_doc(client)
    stale_report = _make_stuck(app["id"], minutes_ago=60)
    mgr = login(new_client(), SENIOR)
    r = mgr.post(f"/api/applications/{app['id']}/qc/start")
    assert r.status_code == 202, r.text
    detail = mgr.get(f"/api/applications/{app['id']}").json()
    assert detail["status"] != "PROCESSING"
    with SessionLocal() as db:
        old = db.get(QualityCheckReport, uuid.UUID(stale_report))
        assert old.status == "REVIEW" and not old.is_current  # failed safe, then superseded


def test_live_processing_run_is_not_interrupted(client):
    app = _draft_with_doc(client)
    _make_stuck(app["id"], minutes_ago=2)
    mgr = login(new_client(), SENIOR)
    r = mgr.post(f"/api/applications/{app['id']}/qc/start")
    assert r.status_code == 409
    assert mgr.get(f"/api/applications/{app['id']}").json()["status"] == "PROCESSING"


def test_late_worker_does_not_touch_superseded_report(client):
    from app.quality_check.service import run_quality_check

    app = _draft_with_doc(client)
    report_id = _make_stuck(app["id"], minutes_ago=1)
    with SessionLocal() as db:
        db.get(QualityCheckReport, uuid.UUID(report_id)).is_current = False
        db.commit()
    run_quality_check(report_id)
    with SessionLocal() as db:
        assert db.get(Application, uuid.UUID(app["id"])).status == "PROCESSING"
        assert db.get(QualityCheckReport, uuid.UUID(report_id)).status == "PROCESSING"


# ---------------------------------------------------------------- 2. audit IP / 3. login throttling


def test_audit_log_ignores_client_supplied_forwarded_for(client):
    c = new_client()
    r = c.post("/api/auth/login", json={"email": SENIOR, "password": STAFF_PASSWORD}, headers={"X-Forwarded-For": "6.6.6.6"})
    assert r.status_code == 200
    with SessionLocal() as db:
        log = db.scalar(select(AuditLog).where(AuditLog.action == "auth.login").order_by(AuditLog.created_at.desc()))
        assert log.ip_address != "6.6.6.6"


def test_login_is_throttled_after_repeated_failures(client):
    c = new_client()
    for _ in range(5):
        assert c.post("/api/auth/login", json={"email": SENIOR, "password": "wrong-pass-1"}).status_code == 401
    r = c.post("/api/auth/login", json={"email": SENIOR, "password": STAFF_PASSWORD})
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_requests"
    # other accounts are unaffected
    assert new_client().post("/api/auth/login", json={"email": OFFICER, "password": STAFF_PASSWORD}).status_code == 200


# ---------------------------------------------------------------- 4/5. configuration


def test_cors_origins_accepts_json_or_comma_list(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example")
    assert Settings().cors_origins == ["https://a.example", "https://b.example"]
    monkeypatch.setenv("CORS_ORIGINS", '["https://a.example"]')
    assert Settings().cors_origins == ["https://a.example"]


def test_production_refuses_unsafe_settings(monkeypatch):
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings()
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("QC_EXECUTION_MODE", "celery")
    monkeypatch.setenv("CORS_ORIGINS", "https://loans.example")
    monkeypatch.setenv("APP_BASE_URL", "https://loans.example")
    monkeypatch.setenv("EMAIL_BACKEND", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("EMAIL_FROM", "no-reply@loans.example")
    monkeypatch.setenv("STORAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    assert Settings().is_production


# ---------------------------------------------------------------- 6/7. disbursements, 10. sanction limits


def _sanctioned(client) -> dict:
    register_student(client)
    app = create_application(client)
    _set_status(app["id"], "SANCTIONED")
    with SessionLocal() as db:
        db.add(LoanSanction(application_id=uuid.UUID(app["id"]), decision="SANCTIONED", sanctioned_amount=Decimal("1000000"), interest_rate=Decimal("9.5"),
                            tenure_months=120, reason="test sanction", decided_by=_user_id(SENIOR)))
        db.commit()
    return app


def test_disbursement_requires_a_manager_who_handled_the_loan(client):
    app = _sanctioned(client)
    admin = login(new_client(), "admin@edvance-demo.in")
    r = admin.post("/api/admin/users", json={"email": "other.mgr@edvance-demo.in", "full_name": "Other Manager", "password": STAFF_PASSWORD,
                                             "role": "loan_manager", "employee_code": "LM-9001", "can_record_decisions": True})
    assert r.status_code == 201, r.text
    body = {"amount": 100000, "payee": "Northfield Institute", "scheduled_date": "2027-01-15"}
    outsider = login(new_client(), "other.mgr@edvance-demo.in")
    assert outsider.post(f"/api/applications/{app['id']}/disbursements", json=body).status_code == 403
    decider = login(new_client(), SENIOR)
    r = decider.post(f"/api/applications/{app['id']}/disbursements", json=body)
    assert r.status_code == 201 and r.json()["tranche_no"] == 1


def test_tranche_numbers_are_not_reused_after_cancellation(client):
    app = _sanctioned(client)
    decider = login(new_client(), SENIOR)
    body = {"amount": 100000, "payee": "Northfield Institute", "scheduled_date": "2027-01-15"}
    first = decider.post(f"/api/applications/{app['id']}/disbursements", json=body).json()
    with SessionLocal() as db:
        db.get(Disbursement, uuid.UUID(first["id"])).status = "cancelled"
        db.commit()
    second = decider.post(f"/api/applications/{app['id']}/disbursements", json=body)
    assert second.status_code == 201 and second.json()["tranche_no"] == 2


def test_sanction_limited_to_request_and_product_tenure(client):
    register_student(client)
    app = create_application(client)  # requests 10,00,000 on EDU-DOM (max tenure 180)
    _set_status(app["id"], "ELIGIBILITY_ASSESSED", assign_to=SENIOR)
    mgr = login(new_client(), SENIOR)
    base = {"decision": "SANCTIONED", "interest_rate": 9.5, "tenure_months": 120, "reason": "Meets bank criteria after review"}
    r = mgr.post(f"/api/applications/{app['id']}/decision", json={**base, "sanctioned_amount": 1500000})
    assert r.status_code == 400 and "requested" in r.json()["error"]["message"]
    r = mgr.post(f"/api/applications/{app['id']}/decision", json={**base, "sanctioned_amount": 900000, "tenure_months": 200})
    assert r.status_code == 400 and "Tenure" in r.json()["error"]["message"]
    r = mgr.post(f"/api/applications/{app['id']}/decision", json={**base, "sanctioned_amount": 900000})
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- 12. withdrawal, 13. manager deactivation


def test_student_can_withdraw_after_submission_but_not_mid_check(client):
    register_student(client)
    app = create_application(client)
    _set_status(app["id"], "PROCESSING")
    assert client.post(f"/api/applications/{app['id']}/withdraw", json={"reason": "Changed plans"}).status_code == 409
    _set_status(app["id"], "MANUAL_REVIEW", assign_to=SENIOR)
    r = client.post(f"/api/applications/{app['id']}/withdraw", json={"reason": "Changed plans"})
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN"
    with SessionLocal() as db:
        assert not db.scalar(select(ApplicationAssignment.is_active).where(ApplicationAssignment.application_id == uuid.UUID(app["id"])))
    assert client.post(f"/api/applications/{app['id']}/withdraw", json={"reason": "Again"}).status_code == 409


def test_deactivating_a_manager_releases_their_assignments(client):
    register_student(client)
    app = create_application(client)
    _set_status(app["id"], "MANUAL_REVIEW", assign_to=OFFICER)
    admin = login(new_client(), "admin@edvance-demo.in")
    r = admin.patch(f"/api/admin/users/{_user_id(OFFICER)}", json={"is_active": False})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        assert db.scalar(select(ApplicationAssignment.id).where(ApplicationAssignment.application_id == uuid.UUID(app["id"]),
                                                                ApplicationAssignment.is_active.is_(True))) is None
    # and a deactivated manager cannot be given new work
    officer_mgr = _manager(OFFICER)
    assert admin.post(f"/api/applications/{app['id']}/assign", json={"manager_id": str(officer_mgr.id)}).status_code == 409
