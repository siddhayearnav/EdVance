"""Regression tests for the gaps found in the end-to-end security check."""
import copy
import io
import threading

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import func, select

from ai_engine.extraction.extractors import extract_fields
from ai_engine.normalize import mask_aadhaar, mask_labelled_aadhaar
from ai_engine.types import PageText
from app.core.config import Settings
from app.core.database import SessionLocal
from app.core.storage import LocalStorage, StorageError, _Cipher
from app.models import AuditLog, Document, LoanSanction
from tests.conftest import CLEAN_DOCS, DEMO_FORM, FIXTURES, create_application, login, new_client, register_student, upload

SECRET = "x" * 40 + "-very-secret"


def _submitted(student, docs=CLEAN_DOCS, scenario="clean", form=None, **kw):
    app = create_application(student, form)
    for name, declared in docs:
        assert upload(student, app["id"], scenario, name, declared, **kw).status_code == 201
    r = student.post(f"/api/applications/{app['id']}/submit")
    assert r.status_code == 200, r.text
    return r.json()


def _manager_for(app):
    for email in ("manager@edvance-demo.in", "officer@edvance-demo.in"):
        c = login(new_client(), email)
        if c.get("/api/auth/me").json()["manager_id"] == app["assigned_manager"]["id"]:
            return c
    raise AssertionError("no assigned manager")


def _together(calls):
    results, barrier = [], threading.Barrier(len(calls))

    def go(call):
        barrier.wait()
        results.append(call().status_code)

    threads = [threading.Thread(target=go, args=(c,)) for c in calls]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return results


# ------------------------------------------------------------------ requests


@pytest.mark.parametrize("body", [
    {"financial": {"tuition_fee": 1e20}}, {"personal": {"applicant_name": "a\x00b"}},
    {"academic_records": [{"level": "secondary", "marks_obtained": 99999999, "max_marks": 999999999}]},
])
def test_unstorable_values_are_refused_not_a_server_error(client, body):
    register_student(client)
    app = create_application(client)
    assert client.patch(f"/api/applications/{app['id']}", json=body).status_code == 422
    assert client.get("/api/applications", params={"q": "\x00"}).status_code == 422


def test_unexpected_errors_are_answered_as_json(client, monkeypatch):
    def broken(*_a, **_k):
        raise RuntimeError("internal detail")

    register_student(client)
    monkeypatch.setattr("app.students.router.get_student_profile", broken)
    r = client.get("/api/students/me")
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error" and "internal detail" not in r.text


def test_oversized_bodies_are_refused_before_sign_in(client):
    big = b"0" * (12 * 1024 * 1024)
    assert client.post("/api/applications/00000000-0000-0000-0000-000000000000/documents", files={"file": ("a.pdf", big)}).status_code == 413
    # no Content-Length: counted while it arrives
    assert client.post("/api/auth/login", content=(big[i:i + 65536] for i in range(0, len(big), 65536)), headers={"Content-Type": "application/json"}).status_code == 413


def test_guesses_sent_together_are_all_counted():
    codes = _together([lambda: new_client().post("/api/auth/login", json={"email": "victim@example.com", "password": "wrong"})] * 12)
    assert codes.count(401) == 5 and codes.count(429) == 7


def test_successful_sign_in_is_not_counted_as_failed(client):
    register_student(client)
    for _ in range(7):
        login(new_client(), "student@example.com", "Student123")
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "auth.login_failed")) == 0


def test_account_creation_is_limited_per_address(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "register_max_per_ip", 2)
    register_student(new_client(), "a@example.com")
    register_student(new_client(), "b@example.com")
    r = new_client().post("/api/auth/register", json={"email": "c@example.com", "password": "Student123", "full_name": "Cc Dd"})
    assert r.status_code == 429


# ------------------------------------------------------------------ loopholes in the loan rules


def test_recognised_college_cannot_be_borrowed_for_another_name(client):
    register_student(client)
    app = create_application(client)
    inst = next(i for i in client.get("/api/catalog/institutions").json() if i["name"] == "Northfield Institute of Technology")
    url = f"/api/applications/{app['id']}"
    course = inst["courses"][0]
    linked = client.patch(url, json={"course": {"institution_id": inst["id"], "course_id": course["id"], "course_name": course["name"], "institution_name": inst["name"]}}).json()
    assert linked["institution_id"] == inst["id"] and linked["course_id"] == course["id"]
    renamed = client.patch(url, json={"course": {"institution_name": "Some Other College"}}).json()
    assert renamed["institution_id"] is None and renamed["course_id"] is None
    assert client.patch(url, json={"course": {"institution_id": inst["id"], "institution_name": "Some Other College"}}).json()["institution_id"] is None


def test_someone_elses_papers_do_not_pass_as_the_co_applicants(client):
    register_student(client, name="Zoya Khan")
    form = copy.deepcopy(DEMO_FORM)
    form["personal"].update(applicant_name="Zoya Khan", applicant_pan=None, applicant_aadhaar_last4=None)
    app = _submitted(client, form=form, belongs_to="co_applicant")
    assert app["qc_status"] == "INCOMPLETE"
    titles = client.get(f"/api/applications/{app['id']}/qc/report").json()["status_reasons"]
    assert "Missing: PAN card" in titles and "Student name mismatch" in titles


def test_same_fee_sheet_from_two_students_is_not_suspicious():
    first, second = new_client(), new_client()
    register_student(first, "one@example.com")
    _submitted(first)
    register_student(second, "two@example.com")
    app = _submitted(second)
    flags = _manager_for(app).get(f"/api/applications/{app['id']}/qc/report").json()["risk_flags"]
    by_id = {d["id"]: d["declared_type"] for d in app["documents"]}
    flagged = {by_id[f["document_id"]] for f in flags if f["flag_type"] == "duplicate_across_applications"}
    assert "pan_card" in flagged and "fee_structure" not in flagged


def test_one_submission_and_one_decision_when_requests_race(client):
    register_student(client)
    app = create_application(client)
    for name, declared in CLEAN_DOCS:
        upload(client, app["id"], "clean", name, declared)
    codes = _together([lambda: client.post(f"/api/applications/{app['id']}/submit")] * 3)
    assert sorted(codes) == [200, 409, 409]
    app = client.get(f"/api/applications/{app['id']}").json()
    assert app["submission_count"] == 1 and app["status"] == "QC_CLEARED"

    login(admin := new_client(), "admin@edvance-demo.in")
    managers = admin.get("/api/admin/managers").json()
    decider = next(m for m in managers if m["can_record_decisions"])
    admin.post(f"/api/applications/{app['id']}/assign", json={"manager_id": decider["id"]})
    m = login(new_client(), decider["email"])
    assert m.post(f"/api/applications/{app['id']}/eligibility/run", json={}).status_code == 201
    yes = {"decision": "SANCTIONED", "sanctioned_amount": 1000000, "interest_rate": 9.5, "tenure_months": 120, "reason": "Approved after review"}
    no = {"decision": "REJECTED", "reason": "Rejected after review"}

    # a value corrected after the assessment makes it out of date
    doc = next(d for d in app["documents"] if d["declared_type"] == "income_certificate")
    field = next(f for f in m.get(f"/api/documents/{doc['id']}").json()["current_version"]["extracted_fields"] if f["field_name"] == "annual_income")
    assert m.post(f"/api/documents/{doc['id']}/fields/{field['id']}/correct", json={"value": "10000", "reason": "Misread"}).status_code == 200
    assert m.post(f"/api/applications/{app['id']}/decision", json=yes).status_code == 409
    assert m.post(f"/api/applications/{app['id']}/eligibility/run", json={}).json()["outcome"] == "DOES_NOT_MEET"

    codes = _together([lambda b=b: m.post(f"/api/applications/{app['id']}/decision", json=b) for b in (yes, no, yes, no)])
    assert codes.count(200) == 1
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(LoanSanction)) == 1

    reasons = [h["reason"] for h in client.get(f"/api/applications/{app['id']}/history").json()]
    assert "Eligibility assessed" in reasons and not any("DOES_NOT_MEET" in (r or "") for r in reasons)


def test_student_report_hides_internal_screening(client):
    register_student(client)
    app = _submitted(client, scenario="discrepant", docs=[d for d in CLEAN_DOCS if d[1] != "fee_structure"] )
    # add the missing sheet so that the run ends in REVIEW
    upload(client, app["id"], "clean", "fee_structure.pdf", "fee_structure")
    client.post(f"/api/applications/{app['id']}/submit")
    rep = client.get(f"/api/applications/{app['id']}/qc/report").json()
    assert rep["status"] == "REVIEW" and rep["results"]
    assert not any("Anomaly" in r for r in rep["status_reasons"])
    for r in rep["results"] + client.get(f"/api/applications/{app['id']}/qc/discrepancies").json():
        assert "resolution_reason" not in r


def test_unreadable_file_verified_by_an_officer_can_be_cleared(client, monkeypatch):
    import app.quality_check.service as service

    real = service.process_document

    def flaky(data, mime, **kw):
        if mime == "image/jpeg":  # the Aadhaar photo
            raise RuntimeError("cannot read")
        return real(data, mime, **kw)

    monkeypatch.setattr(service, "process_document", flaky)
    register_student(client)
    app = _submitted(client)
    assert app["status"] == "MANUAL_REVIEW"
    m = _manager_for(app)
    doc = next(d for d in app["documents"] if d["declared_type"] == "aadhaar")
    assert m.post(f"/api/documents/{doc['id']}/verify", json={"action": "verify_document", "reason": "Read by eye"}).status_code == 200
    assert m.post(f"/api/applications/{app['id']}/qc/start", json={}).status_code == 202
    after = m.get(f"/api/applications/{app['id']}").json()
    rep = m.get(f"/api/applications/{app['id']}/qc/report").json()
    assert rep["pipeline_complete"] is True
    for r in rep["results"]:  # the values the machine could not read
        if r["requires_manual_review"]:
            assert m.post(f"/api/qc/results/{r['id']}/resolve", json={"resolution": "overridden", "reason": "Read by eye"}).status_code == 200
    assert m.post(f"/api/applications/{app['id']}/qc/complete-review", json={"reason": "All read by eye"}).status_code == 200
    assert next(d for d in after["documents"] if d["id"] == doc["id"])["status"] == "VERIFIED"


# ------------------------------------------------------------------ stored data and secrets


def test_aadhaar_numbers_are_masked():
    assert mask_aadhaar("Aadhaar No: 5877 3484 2255") == "Aadhaar No: XXXX XXXX 2255"
    assert mask_aadhaar("587734842255") == "XXXXXXXX2255"
    assert mask_aadhaar("1111 0000 7 395") == "XXXX XXXX 7 395"
    assert mask_aadhaar("VID : 9123 4567 8901 2345") == "VID : XXXX XXXX XXXX 2345"
    assert mask_aadhaar("DOB: 14/03/2004 PIN 411001 Mobile 9876543210") == "DOB: 14/03/2004 PIN 411001 Mobile 9876543210"
    assert mask_labelled_aadhaar("A/c 123456789012\nAadhaar 5877 3484 2255") == "A/c 123456789012\nAadhaar XXXX XXXX 2255"


def test_full_aadhaar_number_is_never_stored(client):
    from scripts.generate_sample_documents import DEMO, aadhaar, to_png

    register_student(client)
    app = create_application(client)
    r = client.post(f"/api/applications/{app['id']}/documents", files={"file": ("a.png", to_png(aadhaar({**DEMO, "aadhaar": "5877 3484 4821"})), "image/png")},
                    data={"declared_type": "aadhaar"})
    client.post(f"/api/applications/{app['id']}/submit")
    detail = client.get(f"/api/documents/{r.json()['id']}")
    assert "4821" in detail.text and "5877" not in detail.text
    fields = {f["field_name"]: f for f in detail.json()["current_version"]["extracted_fields"]}
    assert fields["document_number"]["normalized_value"] == "XXXXXXXX4821"
    with SessionLocal() as db:
        assert "5877" not in db.scalar(select(Document)).versions[0].ocr_text


PROD = dict(environment="production", qc_execution_mode="celery", secret_key=SECRET, cookie_secure=True, cors_origins=["https://a.example"], app_base_url="https://a.example", email_backend="off")


def test_production_needs_an_encryption_key_and_never_prints_secrets():
    with pytest.raises(ValidationError) as e:
        Settings(_env_file=None, **{**PROD, "smtp_password": "mail-pass"})
    assert "STORAGE_ENCRYPTION_KEY" in str(e.value)
    assert SECRET not in str(e.value) and "mail-pass" not in str(e.value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **PROD, storage_encryption_key="not-a-key")
    s = Settings(_env_file=None, **PROD, storage_encryption_key=Fernet.generate_key().decode())
    assert SECRET not in repr(s) and s.storage_encryption_key not in repr(s)


def test_stored_files_are_encrypted_and_older_ones_stay_readable(tmp_path):
    key = Fernet.generate_key().decode()
    plain, sealed = LocalStorage(tmp_path, _Cipher(None)), LocalStorage(tmp_path, _Cipher(key))
    plain.save("old", b"%PDF-old")
    sealed.save("new", b"%PDF-new")
    assert b"%PDF" not in (tmp_path / "new").read_bytes()
    assert sealed.load("old") == b"%PDF-old" and sealed.load("new") == b"%PDF-new"
    for wrong in (plain, LocalStorage(tmp_path, _Cipher(Fernet.generate_key().decode()))):
        with pytest.raises(StorageError):
            wrong.load("new")


# ------------------------------------------------------------------ files and reading


def test_huge_images_and_pages_do_not_exhaust_memory():
    import pymupdf
    from PIL import Image

    from ai_engine.ingestion.validator import IngestionError, validate_upload
    from ai_engine.ocr import service

    buf = io.BytesIO()
    Image.new("1", (9000, 9000)).save(buf, "PNG")
    with pytest.raises(IngestionError) as e:
        validate_upload("a.png", buf.getvalue(), 10_000_000)
    assert e.value.code == "image_too_large"

    seen = []

    class Engine:
        name = "fake"

        def recognize(self, image):
            seen.append(image.size)
            return "word " * 20, 0.9, 20

    doc = pymupdf.open()
    doc.new_page(width=14400, height=14400)
    service.run_ocr(doc.tobytes(), "application/pdf", engine=Engine())
    assert max(seen) <= service.MAX_PAGE_PIXELS


def test_files_with_hindi_names_can_be_opened(client):
    register_student(client)
    app = create_application(client)
    data = (FIXTURES / "clean" / "pan_card.png").read_bytes()
    r = client.post(f"/api/applications/{app['id']}/documents", files={"file": ("पैन.png", data, "image/png")}, data={"declared_type": "pan_card"})
    assert client.get(f"/api/documents/{r.json()['id']}/preview").status_code == 200


def test_misread_capitals_are_repaired():
    f = extract_fields("pan_card", [PageText(page=1, text="INCOME TAX DEPARTMENT\nPAN: TFCPM7183}\nName: Meera lyer\nDate of Birth: 23/01/2004", confidence=0.95, method="t", word_count=9)], 0.6)
    assert f["document_number"].normalized_value == "TFCPM7183J" and f["document_number"].status == "extracted"
    assert f["name"].value == "Meera Iyer" and f["name"].normalized_value == "MEERA IYER"
