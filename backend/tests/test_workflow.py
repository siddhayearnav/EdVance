"""End-to-end workflow tests through the real API with real OCR (pipeline runs inline)."""
import copy

from tests.conftest import CLEAN_DOCS, DEMO_FORM, FIXTURES, create_application, login, new_client, register_student, upload


def _submit_clean(client):
    register_student(client)
    app = create_application(client)
    for fname, dtype in CLEAN_DOCS:
        r = upload(client, app["id"], "clean", fname, dtype)
        assert r.status_code == 201, r.text
    r = client.post(f"/api/applications/{app['id']}/submit")
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_validation(client):
    register_student(client)
    app = create_application(client)
    with open(FIXTURES / "invalid" / "fake.pdf", "rb") as f:
        r = client.post(f"/api/applications/{app['id']}/documents", files={"file": ("fake.pdf", f, "application/pdf")}, data={"declared_type": "pan_card"})
    assert r.status_code == 415
    with open(FIXTURES / "invalid" / "truncated.png", "rb") as f:
        r = client.post(f"/api/applications/{app['id']}/documents", files={"file": ("t.png", f, "image/png")}, data={"declared_type": "pan_card"})
    assert r.status_code == 400 and r.json()["error"]["details"]["code"] == "corrupted_file"
    r = upload(client, app["id"], "clean", "pan_card.png", "not_a_type")
    assert r.status_code == 400
    r = upload(client, app["id"], "clean", "pan_card.png", "pan_card")
    assert r.status_code == 201
    doc = r.json()
    assert doc["current_version"]["sha256"] and doc["status"] == "UPLOADED"
    # secure preview only for the owner
    assert client.get(f"/api/documents/{doc['id']}/preview").status_code == 200
    other = new_client()
    register_student(other, email="x@example.com", name="Other Person")
    assert other.get(f"/api/documents/{doc['id']}/preview").status_code == 404


def test_submit_requires_complete_form(client):
    register_student(client)
    r = client.post("/api/applications", json={})
    app_id = r.json()["id"]
    r = client.post(f"/api/applications/{app_id}/submit")
    assert r.status_code == 422 and "missing" in r.json()["error"]["details"]


def test_clean_application_passes_qc_then_eligibility_and_decision(client):
    app = _submit_clean(client)
    assert app["status"] == "QC_CLEARED", app["status"]
    assert app["qc_status"] == "PASS"
    report = client.get(f"/api/applications/{app['id']}/qc/report").json()
    assert report["status"] == "PASS"
    # Student cannot run eligibility or decide
    assert client.post(f"/api/applications/{app['id']}/eligibility/run", json={}).status_code == 403

    mgr = login(new_client(), "manager@edvance-demo.in")
    full = mgr.get(f"/api/qc/reports/{report['id']}").json()
    assert full["pipeline_complete"] and all(s == "ok" for s in full["stage_status"].values())
    assert full["summary"]["documents_missing"] == []
    detail = mgr.get(f"/api/applications/{app['id']}").json()
    assert detail["assigned_manager"] is not None  # auto-assigned
    # whoever is assigned runs eligibility
    assigned_email = "manager@edvance-demo.in" if "Priya" in detail["assigned_manager"]["name"] else "officer@edvance-demo.in"
    mgr = login(new_client(), assigned_email)
    r = mgr.post(f"/api/applications/{app['id']}/eligibility/run", json={"notes": "test"})
    assert r.status_code == 201, r.text
    elig = r.json()
    assert elig["outcome"] in ("MEETS_CRITERIA", "UNRESOLVED", "DOES_NOT_MEET")
    by_code = {x["code"]: x for x in elig["rule_results"]}
    assert by_code["min_academic_percentage"]["outcome"] == "passed" and "marksheet" in by_code["min_academic_percentage"]["source"]
    assert by_code["credit_score_check"]["outcome"] == "not_applicable"
    assert mgr.get(f"/api/applications/{app['id']}").json()["status"] == "ELIGIBILITY_ASSESSED"

    decision = {"decision": "SANCTIONED", "sanctioned_amount": 1000000, "interest_rate": 9.5, "tenure_months": 120, "reason": "Meets bank criteria after review"}
    if assigned_email == "officer@edvance-demo.in":  # officer lacks decision authority
        assert mgr.post(f"/api/applications/{app['id']}/decision", json=decision).status_code == 403
        admin = login(new_client(), "admin@edvance-demo.in")
        managers = admin.get("/api/admin/managers").json()
        senior = next(m for m in managers if m["employee_code"] == "LM-1001")
        assert admin.post(f"/api/applications/{app['id']}/assign", json={"manager_id": senior["id"]}).status_code == 200
        mgr = login(new_client(), "manager@edvance-demo.in")
    r = mgr.post(f"/api/applications/{app['id']}/decision", json=decision)
    assert r.status_code == 200, r.text
    final = client.get(f"/api/applications/{app['id']}").json()
    assert final["status"] == "SANCTIONED"
    history = [h["to_status"] for h in client.get(f"/api/applications/{app['id']}/history").json()]
    assert history == ["DRAFT", "SUBMITTED", "PROCESSING", "QC_CLEARED", "ELIGIBILITY_ASSESSED", "SANCTIONED"] or "SANCTIONED" in history
    notes = client.get("/api/notifications").json()
    assert notes["unread"] >= 2


def test_discrepant_application_goes_to_review_and_manager_resolves(client):
    register_student(client)
    app = create_application(client)
    docs = [("pan_card.png", "pan_card"), ("aadhaar.jpg", "aadhaar"), ("marksheet_class12.png", "marksheet"), ("admission_letter.pdf", "admission_letter"),
            ("income_certificate.pdf", "income_certificate")]
    for fname, dtype in docs:
        assert upload(client, app["id"], "discrepant", fname, dtype).status_code == 201
    # fee structure uploaded under the wrong category on purpose (classifier must not trust the student)
    assert upload(client, app["id"], "clean", "fee_structure.pdf", "bank_statement").status_code == 201
    r = client.post(f"/api/applications/{app['id']}/submit")
    assert r.status_code == 200
    assert r.json()["status"] == "MANUAL_REVIEW", r.json()["status"]
    assert r.json()["qc_status"] == "REVIEW"

    mgr_any = login(new_client(), "manager@edvance-demo.in")
    detail = mgr_any.get(f"/api/applications/{app['id']}").json()
    email = "manager@edvance-demo.in" if "Priya" in detail["assigned_manager"]["name"] else "officer@edvance-demo.in"
    mgr = login(new_client(), email)
    rep = mgr.get(f"/api/applications/{app['id']}/qc/report").json()
    codes = {r_["code"] for r_ in rep["results"] if r_["status"] != "pass"}
    assert {"dob_mismatch", "income_mismatch", "academic_score_mismatch", "name_minor_variation", "declared_type_mismatch"} <= codes, codes
    assert {f["flag_type"] for f in rep["risk_flags"]} >= {"editing_software_metadata"}
    disc = mgr.get(f"/api/applications/{app['id']}/qc/discrepancies").json()
    assert all(d["value_a"] is not None and d["source_b"] for d in disc if d["code"] != "admission_provisional")

    # cannot clear with open items
    r = mgr.post(f"/api/applications/{app['id']}/qc/complete-review", json={"reason": "Trying too early"})
    assert r.status_code == 422

    # a non-assigned manager cannot act
    other_email = "officer@edvance-demo.in" if email == "manager@edvance-demo.in" else "manager@edvance-demo.in"
    other = login(new_client(), other_email)
    first = next(r_ for r_ in rep["results"] if r_["requires_manual_review"])
    assert other.post(f"/api/qc/results/{first['id']}/resolve", json={"resolution": "overridden", "reason": "Not mine"}).status_code == 403

    # correct an extracted field (audit trail)
    docs_list = mgr.get(f"/api/applications/{app['id']}/documents").json()
    pan = next(d for d in docs_list if d["effective_type"] == "pan_card")
    dob_field = next(f for f in pan["current_version"]["extracted_fields"] if f["field_name"] == "date_of_birth")
    r = mgr.post(f"/api/documents/{pan['id']}/fields/{dob_field['id']}/correct", json={"value": "14/03/2004", "reason": "Checked against original; OCR misread"})
    assert r.status_code == 200 and r.json()["status"] == "corrected" and r.json()["normalized_value"] == "2004-03-14"
    hist = mgr.get(f"/api/documents/{pan['id']}/verification-history").json()
    assert hist[0]["previous_value"] == "14/08/2004" and hist[0]["corrected_value"] == "14/03/2004" and hist[0]["reviewer"] and hist[0]["reason"]

    # resolving high-severity findings as 'confirmed' blocks clearing -> request documents instead
    for item in rep["results"]:
        if item["requires_manual_review"]:
            res = "confirmed" if item["code"] == "income_mismatch" else "overridden"
            assert mgr.post(f"/api/qc/results/{item['id']}/resolve", json={"resolution": res, "reason": "Reviewed against original documents"}).status_code == 200
    for fl in rep["risk_flags"]:
        assert mgr.post(f"/api/qc/flags/{fl['id']}/review", json={"status": "dismissed", "reason": "Verified with the institution"}).status_code == 200
    r = mgr.post(f"/api/applications/{app['id']}/qc/complete-review", json={"reason": "All reviewed"})
    assert r.status_code == 422 and "High-severity" in r.json()["error"]["message"]
    r = mgr.post(f"/api/applications/{app['id']}/request-documents", json={"reason": "Income certificate value does not match declared income", "document_types": ["income_certificate"]})
    assert r.status_code == 200 and r.json()["status"] == "INCOMPLETE"

    # student fixes the form, replaces the document and resubmits; previous versions are kept
    form = copy.deepcopy(DEMO_FORM)
    sdocs = client.get(f"/api/applications/{app['id']}/documents").json()
    inc = next(d for d in sdocs if d["declared_type"] == "income_certificate")
    with open(FIXTURES / "clean" / "income_certificate.pdf", "rb") as f:
        r = client.post(f"/api/documents/{inc['id']}/replace", files={"file": ("income_certificate.pdf", f, "application/pdf")}, data={"reason": "Correct certificate"})
    assert r.status_code == 200 and r.json()["current_version_no"] == 2 and len(r.json()["versions"]) == 2
    assert client.patch(f"/api/applications/{app['id']}", json={"current_step": 7, "academic_records": form["academic_records"]}).status_code == 200
    r = client.post(f"/api/applications/{app['id']}/submit")
    assert r.status_code == 200
    assert r.json()["submission_count"] == 2
    reports = mgr.get(f"/api/applications/{app['id']}/qc/reports").json()
    assert len(reports) == 2 and sum(1 for x in reports if x["is_current"]) == 1  # history kept


def test_incomplete_application_returns_to_student(client):
    register_student(client)
    app = create_application(client)
    for fname, dtype in CLEAN_DOCS[:3]:  # no admission letter, fee structure, income certificate
        assert upload(client, app["id"], "clean", fname, dtype).status_code == 201
    r = client.post(f"/api/applications/{app['id']}/submit")
    assert r.json()["status"] == "INCOMPLETE" and r.json()["qc_status"] == "INCOMPLETE"
    rep = client.get(f"/api/applications/{app['id']}/qc/report").json()
    assert set(rep["summary"]["documents_missing"]) == {"Admission letter", "Fee structure", "Co-applicant income certificate"}
    assert rep["risk_flags"] == []  # internal screening not exposed to students
    notes = client.get("/api/notifications").json()["items"]
    assert any(n["category"] == "action_required" for n in notes)
    # student can edit again and resubmit
    for fname, dtype in CLEAN_DOCS[3:]:
        assert upload(client, app["id"], "clean", fname, dtype).status_code == 201
    r = client.post(f"/api/applications/{app['id']}/submit")
    assert r.json()["status"] == "QC_CLEARED"


def test_ocr_failure_never_passes(client, monkeypatch):
    import ai_engine.ocr.engines as engines

    def broken(*a, **k):
        raise engines.OCRUnavailableError("simulated OCR outage")

    monkeypatch.setattr(engines.TesseractEngine, "recognize", broken)
    register_student(client)
    app = create_application(client)
    for fname, dtype in CLEAN_DOCS:
        upload(client, app["id"], "clean", fname, dtype)
    r = client.post(f"/api/applications/{app['id']}/submit")
    body = r.json()
    assert body["qc_status"] == "REVIEW" and body["status"] == "MANUAL_REVIEW"
    mgr = login(new_client(), "manager@edvance-demo.in")
    rep = mgr.get(f"/api/applications/{app['id']}/qc/report").json()
    assert rep["pipeline_complete"] is False and rep["stage_status"]["ocr"] == "failed"


def test_invalid_status_transitions(client):
    app = _submit_clean(client)
    # already submitted: cannot edit or resubmit
    assert client.patch(f"/api/applications/{app['id']}", json={"current_step": 3}).status_code == 409
    assert client.post(f"/api/applications/{app['id']}/submit").status_code == 409
    mgr = login(new_client(), "manager@edvance-demo.in")
    detail = mgr.get(f"/api/applications/{app['id']}").json()
    email = "manager@edvance-demo.in" if "Priya" in detail["assigned_manager"]["name"] else "officer@edvance-demo.in"
    mgr = login(new_client(), email)
    # decision before eligibility is not allowed
    r = mgr.post(f"/api/applications/{app['id']}/decision", json={"decision": "REJECTED", "reason": "Trying to skip eligibility"})
    assert r.status_code in (403, 409)


def test_analytics_use_real_data(client):
    admin = login(new_client(), "admin@edvance-demo.in")
    empty = admin.get("/api/analytics/overview").json()
    assert empty["total_applications"] == 0 and empty["avg_qc_processing_seconds"] is None
    _submit_clean(client)
    data = admin.get("/api/analytics/overview").json()
    assert data["total_applications"] == 1 and data["qc"]["PASS"] == 1 and data["avg_qc_processing_seconds"] > 0
    health = admin.get("/api/admin/system/health").json()
    assert health["database"]["status"] == "ok" and health["ocr"]["status"] == "ok"
