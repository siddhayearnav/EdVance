"""Marking payouts as paid or cancelled, and the calculated repayment plan."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.managers.repayment import build_repayment_plan, first_payment_date
from app.models import Application, AuditLog, LoanSanction, User
from tests.conftest import STAFF_PASSWORD, create_application, login, new_client, register_student

SENIOR = "manager@edvance-demo.in"  # can record decisions
OFFICER = "officer@edvance-demo.in"  # cannot
IST = timezone(timedelta(hours=5, minutes=30))


def _today() -> date:
    return datetime.now(IST).date()


def _sanctioned(client, *, decision: str = "SANCTIONED") -> str:
    """A decided application for the signed-in student: 10,00,000 at 9.5% for 120 months."""
    register_student(client)
    app_id = create_application(client)["id"]
    ok = decision == "SANCTIONED"
    with SessionLocal() as db:
        db.get(Application, uuid.UUID(app_id)).status = decision
        db.add(LoanSanction(application_id=uuid.UUID(app_id), decision=decision, sanctioned_amount=Decimal("1000000") if ok else None,
                            interest_rate=Decimal("9.5") if ok else None, tenure_months=120 if ok else None, reason="test decision",
                            decided_by=db.scalar(select(User.id).where(User.email == SENIOR))))
        db.commit()
    return app_id


def _schedule(manager, app_id: str, amount: int = 400000) -> dict:
    r = manager.post(f"/api/applications/{app_id}/disbursements", json={"amount": amount, "payee": "Northfield Institute", "scheduled_date": "2027-01-15"})
    assert r.status_code == 201, r.text
    return r.json()


def _pay(manager, app_id: str, payout_id: str, **body):
    return manager.post(f"/api/applications/{app_id}/disbursements/{payout_id}/mark-paid", json={"paid_on": _today().isoformat(), **body})


def _cancel(manager, app_id: str, payout_id: str, reason: str = "College changed its fee schedule"):
    return manager.post(f"/api/applications/{app_id}/disbursements/{payout_id}/cancel", json={"reason": reason})


# ---------------------------------------------------------------- payouts


def test_manager_marks_payout_paid_and_student_sees_it(client):
    app_id = _sanctioned(client)
    mgr = login(new_client(), SENIOR)
    p = _schedule(mgr, app_id)
    r = _pay(mgr, app_id, p["id"], reference="UTR12345")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "released"
    seen = client.get(f"/api/applications/{app_id}/decision").json()["disbursements"][0]
    assert (seen["status"], seen["reference"], seen["paid_on"]) == ("released", "UTR12345", _today().isoformat())


def test_cancelled_payout_keeps_its_reason_and_frees_the_amount(client):
    app_id = _sanctioned(client)
    mgr = login(new_client(), SENIOR)
    p = _schedule(mgr, app_id, 1000000)
    r = _cancel(mgr, app_id, p["id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"
    assert client.get(f"/api/applications/{app_id}/decision").json()["disbursements"][0]["cancel_reason"] == "College changed its fee schedule"
    assert _schedule(mgr, app_id, 1000000)["tranche_no"] == 2


def test_paid_and_cancelled_payouts_are_final(client):
    app_id = _sanctioned(client)
    mgr = login(new_client(), SENIOR)
    paid, cancelled = _schedule(mgr, app_id), _schedule(mgr, app_id)
    assert _pay(mgr, app_id, paid["id"]).status_code == 200
    assert _cancel(mgr, app_id, cancelled["id"]).status_code == 200
    for p in (paid, cancelled):
        assert _pay(mgr, app_id, p["id"]).status_code == 409
        assert _cancel(mgr, app_id, p["id"]).status_code == 409


@pytest.mark.parametrize("offset_days", [1, -1])
def test_paid_date_must_fall_between_sanction_and_today(client, offset_days):
    app_id = _sanctioned(client)  # sanctioned today, so both tomorrow and yesterday are out of range
    mgr = login(new_client(), SENIOR)
    p = _schedule(mgr, app_id)
    assert _pay(mgr, app_id, p["id"], paid_on=(_today() + timedelta(days=offset_days)).isoformat()).status_code == 400


def test_only_an_authorised_manager_who_handled_the_loan_can_change_payouts(client):
    app_id = _sanctioned(client)
    p = _schedule(login(new_client(), SENIOR), app_id)
    admin = login(new_client(), "admin@edvance-demo.in")
    r = admin.post("/api/admin/users", json={"email": "other.mgr@edvance-demo.in", "full_name": "Other Manager", "password": STAFF_PASSWORD,
                                             "role": "loan_manager", "employee_code": "LM-9001", "can_record_decisions": True})
    assert r.status_code == 201, r.text
    for who in (client, admin, login(new_client(), OFFICER), login(new_client(), "other.mgr@edvance-demo.in")):
        assert _pay(who, app_id, p["id"]).status_code == 403
        assert _cancel(who, app_id, p["id"]).status_code == 403


def test_payout_must_belong_to_the_application_in_the_url(client):
    first = _sanctioned(client)
    mgr = login(new_client(), SENIOR)
    p = _schedule(mgr, first)
    other = create_application(client)["id"]
    with SessionLocal() as db:
        db.get(Application, uuid.UUID(other)).status = "SANCTIONED"
        db.add(LoanSanction(application_id=uuid.UUID(other), decision="SANCTIONED", sanctioned_amount=Decimal("500000"), interest_rate=Decimal("9.5"),
                            tenure_months=60, reason="test decision", decided_by=db.scalar(select(User.id).where(User.email == SENIOR))))
        db.commit()
    assert _pay(mgr, other, p["id"]).status_code == 404


def test_every_payout_step_notifies_the_student_and_is_audited(client):
    app_id = _sanctioned(client)
    mgr = login(new_client(), SENIOR)
    a, b = _schedule(mgr, app_id), _schedule(mgr, app_id)
    _pay(mgr, app_id, a["id"])
    _cancel(mgr, app_id, b["id"])
    titles = [n["title"] for n in client.get("/api/notifications").json()["items"]]
    assert (titles.count("Payout scheduled"), titles.count("Payout paid"), titles.count("Payout cancelled")) == (2, 1, 1)
    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == app_id)))
    assert {"disbursement.paid", "disbursement.cancel"} <= actions


# ---------------------------------------------------------------- repayment plan


def test_plan_matches_the_standard_loan_formula_and_ends_at_zero():
    plan = build_repayment_plan(Decimal("1000000"), Decimal("9.5"), 120, date(2031, 8, 1))
    # Hand-checked: 1000000 * r * (1+r)^120 / ((1+r)^120 - 1) with r = 9.5/1200
    assert plan["monthly_payment"] == Decimal("12939.76")
    rows = plan["installments"]
    assert len(rows) == 120
    assert (rows[0]["interest"], rows[0]["principal"]) == (Decimal("7916.67"), Decimal("5023.09"))
    assert rows[-1]["balance"] == 0
    assert sum(r["principal"] for r in rows) == Decimal("1000000")
    assert plan["total_payment"] == sum(r["payment"] for r in rows) == Decimal("1000000") + plan["total_interest"]
    assert abs(rows[-1]["payment"] - plan["monthly_payment"]) < 2  # rounding only


def test_interest_free_plan_splits_the_amount_and_last_payment_absorbs_rounding():
    plan = build_repayment_plan(Decimal("100000"), Decimal("0"), 7, date(2030, 1, 1))
    assert plan["monthly_payment"] == Decimal("14285.71")
    assert plan["total_interest"] == 0
    assert plan["installments"][-1]["payment"] == Decimal("14285.74")


def test_month_end_due_dates_do_not_drift():
    plan = build_repayment_plan(Decimal("100000"), Decimal("9"), 6, date(2030, 1, 31))
    assert [r["due_date"] for r in plan["installments"]][:3] == [date(2030, 1, 31), date(2030, 2, 28), date(2030, 3, 31)]


def test_repayment_starts_after_the_course_and_grace_period():
    assert first_payment_date(date(2026, 12, 1), date(2026, 8, 1), 48, 12) == date(2031, 8, 1)
    # Course dates unknown: count from the approval
    assert first_payment_date(date(2026, 12, 1), None, None, 12) == date(2027, 12, 1)
    # Never before the month after approval, even if the course already ended
    assert first_payment_date(date(2026, 12, 1), date(2020, 1, 1), 12, 0) == date(2027, 1, 1)


def test_student_gets_plan_from_the_approved_terms(client):
    app_id = _sanctioned(client)
    r = client.get(f"/api/applications/{app_id}/repayment-plan")
    assert r.status_code == 200, r.text
    plan = r.json()
    assert (plan["principal"], plan["interest_rate"], plan["tenure_months"], plan["monthly_payment"]) == (1000000, 9.5, 120, 12939.76)
    # Course 2026-08-01 + 48 months + the product's 12-month moratorium
    assert (plan["first_payment_date"], plan["last_payment_date"], plan["grace_months"]) == ("2031-08-01", "2041-07-01", 12)
    assert len(plan["installments"]) == 120


def test_plan_is_private_and_only_exists_for_approved_loans(client):
    app_id = _sanctioned(client, decision="REJECTED")
    assert client.get(f"/api/applications/{app_id}/repayment-plan").json() is None
    stranger = new_client()
    register_student(stranger, email="stranger@example.com", name="Someone Else")
    assert stranger.get(f"/api/applications/{app_id}/repayment-plan").status_code == 404
