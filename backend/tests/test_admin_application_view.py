"""Administrators can read every submitted application but cannot act on it."""
from tests.conftest import create_application, login, new_client, register_student, upload


def test_admin_reads_application_but_cannot_change_it(client):
    register_student(client)
    app_id = create_application(client)["id"]
    r = upload(client, app_id, "clean", "pan_card.png", "pan_card")
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    assert client.post(f"/api/applications/{app_id}/submit").status_code == 200

    admin = login(new_client(), "admin@edvance-demo.in")
    assert app_id in [a["id"] for a in admin.get("/api/applications").json()["items"]]
    # everything the detail and document pages load
    for path in (
        f"/applications/{app_id}", f"/applications/{app_id}/history", f"/applications/{app_id}/qc/report", f"/applications/{app_id}/eligibility",
        f"/applications/{app_id}/decision", f"/documents/{doc_id}", f"/documents/{doc_id}/verification-history", f"/documents/{doc_id}/preview",
        "/catalog/document-types",
    ):
        assert admin.get(f"/api{path}").status_code == 200, path

    reason = {"reason": "Administrator should not do this"}
    before = admin.get(f"/api/applications/{app_id}").json()
    for path, body in (
        (f"/applications/{app_id}/qc/start", {}),
        (f"/applications/{app_id}/qc/complete-review", reason),
        (f"/applications/{app_id}/request-documents", {**reason, "document_types": ["pan_card"]}),
        (f"/applications/{app_id}/eligibility/run", {}),
        (f"/applications/{app_id}/decision", {**reason, "decision": "REJECTED"}),
        (f"/documents/{doc_id}/verify", {**reason, "action": "verify_document"}),
        (f"/documents/{doc_id}/request-replacement", reason),
    ):
        assert admin.post(f"/api{path}", json=body).status_code == 403, path
    assert admin.patch(f"/api/applications/{app_id}", json={"current_step": 2}).status_code == 403
    assert admin.get(f"/api/applications/{app_id}").json() == before
