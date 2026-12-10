"""Unit tests for the AI engine (no database): ingestion, OCR, classification, extraction,
normalisation, completeness, cross-validation, anomaly screening and QC decisions."""
from datetime import date

import pytest

from ai_engine.classification.classifier import classify
from ai_engine.completeness.checker import check_completeness, evaluate_condition
from ai_engine.cross_validation.validator import cross_validate
from ai_engine.extraction.extractors import extract_fields
from ai_engine.ingestion.validator import IngestionError, validate_upload
from ai_engine.normalize import course_similarity, name_similarity, org_similarity, parse_amount, parse_date
from ai_engine.ocr.service import run_ocr
from ai_engine.pipeline import assess_application, decide_status, process_document
from ai_engine.types import DocumentData, ExtractedField, Finding
from app.seed import REQUIREMENTS
from tests.conftest import FIXTURES

MAX = 10 * 1024 * 1024


# ------------------------------------------------------------------ ingestion

@pytest.mark.parametrize("name,code", [("fake.pdf", "invalid_format"), ("notes.txt", "invalid_extension"),
                                        ("png_named_as.jpg", "format_mismatch"), ("truncated.png", "corrupted_file")])
def test_ingestion_rejects_invalid_files(name, code):
    with pytest.raises(IngestionError) as e:
        validate_upload(name, (FIXTURES / "invalid" / name).read_bytes(), MAX)
    assert e.value.code == code


def test_ingestion_size_limit_and_metadata():
    data = (FIXTURES / "clean" / "pan_card.png").read_bytes()
    with pytest.raises(IngestionError) as e:
        validate_upload("pan_card.png", data, 1000)
    assert e.value.code == "file_too_large"
    res = validate_upload("pan_card.png", data, MAX)
    assert res.mime_type == "image/png" and len(res.sha256) == 64 and res.page_count == 1
    pdf = validate_upload("admission_letter.pdf", (FIXTURES / "discrepant" / "admission_letter.pdf").read_bytes(), MAX)
    assert pdf.metadata["producer"].startswith("Adobe Photoshop") and pdf.metadata["has_text_layer"]


# ------------------------------------------------------------------ OCR + classification + extraction (real Tesseract)

@pytest.mark.parametrize("filename,expected", [
    ("pan_card.png", "pan_card"), ("aadhaar.jpg", "aadhaar"), ("marksheet_class12.png", "marksheet"),
    ("admission_letter.pdf", "admission_letter"), ("fee_structure.pdf", "fee_structure"), ("income_certificate.pdf", "income_certificate"),
])
def test_ocr_and_classification(filename, expected):
    data = (FIXTURES / "clean" / filename).read_bytes()
    mime = validate_upload(filename, data, MAX).mime_type
    result = process_document(data, mime)
    assert result.classification.doc_type == expected, result.classification
    assert result.classification.confident and result.classification.confidence >= 0.55
    assert result.ocr.mean_confidence > 0.6


def test_scanned_pdf_uses_ocr_and_text_pdf_uses_text_layer():
    scanned = run_ocr((FIXTURES / "clean" / "fee_structure.pdf").read_bytes(), "application/pdf")
    assert scanned.pages[0].method == "tesseract"
    digital = run_ocr((FIXTURES / "clean" / "income_certificate.pdf").read_bytes(), "application/pdf")
    assert digital.pages[0].method == "pdf_text_layer"


def test_extraction_marksheet_from_image():
    data = (FIXTURES / "clean" / "marksheet_class12.png").read_bytes()
    r = process_document(data, "image/png")
    f = r.fields
    assert f["student_name"].normalized_value == "AARAV SHARMA"
    assert f["marks_obtained"].normalized_value == "438.00"
    assert f["max_marks"].normalized_value == "500.00"
    assert f["percentage"].normalized_value == "87.60"
    assert f["passing_year"].normalized_value == "2022"
    for fld in f.values():
        assert fld.source_page == 1 and 0 < fld.confidence <= 1 and fld.status in ("extracted", "low_confidence")


def test_extraction_fee_and_income_and_admission():
    fee = process_document((FIXTURES / "clean" / "fee_structure.pdf").read_bytes(), "application/pdf").fields
    assert fee["total_expenses"].normalized_value == "1200000.00" and fee["tuition_fee"].normalized_value == "800000.00"
    inc = process_document((FIXTURES / "clean" / "income_certificate.pdf").read_bytes(), "application/pdf").fields
    assert inc["annual_income"].normalized_value == "960000.00" and inc["holder_name"].normalized_value == "RAJESH SHARMA"
    adm = process_document((FIXTURES / "discrepant" / "admission_letter.pdf").read_bytes(), "application/pdf").fields
    assert adm["admission_status"].normalized_value == "provisional" and adm["course_duration_months"].normalized_value == "48"


def test_extraction_never_invents_values():
    fields = extract_fields("income_certificate", [__import__("ai_engine.types", fromlist=["PageText"]).PageText(1, "INCOME CERTIFICATE\nnothing useful here", 0.9, "x", 4)])
    assert fields["annual_income"].value is None and fields["annual_income"].status == "not_found" and fields["annual_income"].confidence == 0


def test_classifier_flags_ambiguous_text():
    c = classify("Some random note about the weather and a shopping list")
    assert c.doc_type == "unknown" and not c.confident


# ------------------------------------------------------------------ normalisation

def test_normalisers():
    assert parse_amount("Rs. 4,50,000/-") == 450000
    assert parse_amount("₹ 12.5 lakh") == 1250000
    assert parse_date("14/03/2004") == date(2004, 3, 14)
    assert parse_date("15 June 2026") == date(2026, 6, 15)
    assert name_similarity("Mr. AARAV SHARMA", "Aarav Sharma") == 1.0
    assert name_similarity("A Sharma", "Aarav Sharma") >= 0.97
    assert name_similarity("Aarav Kumar Sharma", "Aarav Sharma") >= 0.97
    assert name_similarity("Arav Sharma", "Aarav Sharma") < 0.97
    assert name_similarity("Rohan Verma", "Aarav Sharma") < 0.8  # below the mismatch threshold
    assert org_similarity("Northfield Institute of Technology", "NORTHFIELD INSTITUTE OF TECHNOLOGY, PUNE") >= 0.85
    assert course_similarity("B.Tech CSE", "Bachelor of Technology in Computer Science and Engineering") >= 0.8


# ------------------------------------------------------------------ completeness / cross-validation / decision helpers

def doc(doc_id, typ, fields=None, belongs="student", ok=True, sha=None, text_len=500, conf=0.95, declared=None, metadata=None, verified=False):
    return DocumentData(document_id=doc_id, label=f"{typ} ({doc_id})", declared_type=declared or typ, effective_type=typ, classification_confidence=0.95,
                        belongs_to=belongs, sha256=sha or doc_id * 8, page_count=1, processing_ok=ok, ocr_confidence=conf, text_length=text_len,
                        fields={k: ExtractedField(k, v, v, 0.9, 1, "extracted") for k, v in (fields or {}).items()}, metadata=metadata or {}, manually_verified=verified)


FULL_SET = [
    doc("d1", "pan_card", {"name": "AARAV SHARMA", "date_of_birth": "2004-03-14", "document_number": "ABCPS1234K"}),
    doc("d2", "marksheet", {"student_name": "AARAV SHARMA", "percentage": "87.60", "marks_obtained": "438.00", "passing_year": "2022"}),
    doc("d3", "admission_letter", {"student_name": "AARAV SHARMA", "college": "Northfield Institute of Technology", "course": "B.Tech Computer Science and Engineering", "course_duration_months": "48", "admission_status": "confirmed"}),
    doc("d4", "fee_structure", {"institution": "Northfield Institute of Technology", "course": "B.Tech Computer Science and Engineering", "total_expenses": "1200000.00", "tuition_fee": "800000.00"}),
    doc("d5", "income_certificate", {"holder_name": "RAJESH SHARMA", "annual_income": "960000.00", "certificate_date": date.today().isoformat()}, belongs="co_applicant"),
]
FORM = {
    "applicant_name": "Aarav Sharma", "applicant_dob": "2004-03-14", "applicant_pan": "ABCPS1234K", "institution_name": "Northfield Institute of Technology",
    "course_name": "B.Tech Computer Science and Engineering", "course_duration_months": 48, "requested_amount": "1000000", "tuition_fee": "800000",
    "academic_records": [{"level": "higher_secondary", "percentage": "87.60", "marks_obtained": "438", "passing_year": 2022}],
    "co_applicants": [{"full_name": "Rajesh Sharma", "relationship_to_student": "father", "annual_income": "960000", "occupation_type": "self_employed"}],
}
CTX = {"studying_abroad": False, "co_applicant": {"occupation_type": "self_employed"}}
STAGES_OK = {s: "ok" for s in ["ingestion", "ocr", "classification", "extraction"]}


def test_condition_language():
    assert evaluate_condition({"field": "co_applicant.occupation_type", "op": "eq", "value": "salaried"}, {"co_applicant": {"occupation_type": "salaried"}})
    assert not evaluate_condition({"field": "studying_abroad", "op": "truthy"}, {"studying_abroad": False})
    assert evaluate_condition({"any": [{"field": "a", "op": "gt", "value": 5}, {"field": "b", "op": "eq", "value": 1}]}, {"a": 1, "b": 1})


def test_completeness_full_set_and_missing():
    findings, summary = check_completeness(REQUIREMENTS, CTX, FULL_SET)
    assert summary["required_total"] == summary["required_satisfied"] == 6
    assert not [f for f in findings if f.blocks_completeness]
    findings, summary = check_completeness(REQUIREMENTS, CTX, FULL_SET[:3])
    missing = {f.title for f in findings if f.code == "missing_mandatory_document"}
    assert missing == {"Missing: Fee structure", "Missing: Co-applicant income certificate"}


def test_completeness_conditional_and_expiry_and_duplicates():
    ctx = {"studying_abroad": True, "co_applicant": {"occupation_type": "salaried"}}
    findings, _ = check_completeness(REQUIREMENTS, ctx, FULL_SET)
    titles = {f.title for f in findings if f.blocks_completeness}
    assert "Missing: Passport (study abroad)" in titles and "Missing: Co-applicant salary slips (last 3 months)" in titles
    expired = FULL_SET + [doc("d6", "passport", {"name": "AARAV SHARMA", "document_number": "K1234567", "expiry_date": "2020-01-01"})]
    findings, _ = check_completeness(REQUIREMENTS, {"studying_abroad": True, "co_applicant": {}}, expired)
    assert any(f.code == "document_expired" and f.blocks_completeness for f in findings)
    dup = FULL_SET + [doc("d7", "pan_card", {"name": "AARAV SHARMA"}, sha="d1" * 8)]
    findings, _ = check_completeness(REQUIREMENTS, CTX, dup)
    assert any(f.code == "duplicate_document" for f in findings)


def test_misclassified_upload_does_not_satisfy_requirement():
    docs = FULL_SET[:3] + [doc("d4", "bank_statement", {}, declared="fee_structure")] + FULL_SET[4:]
    findings, _ = check_completeness(REQUIREMENTS, CTX, docs)
    fee = next(f for f in findings if f.title == "Missing: Fee structure")
    assert fee.requires_manual_review and not fee.blocks_completeness  # route to human, don't bounce to student
    assert any(f.code == "declared_type_mismatch" for f in findings)


def test_cross_validation_detects_discrepancies():
    docs = [
        doc("d1", "pan_card", {"name": "AARAV SHARMA", "date_of_birth": "2004-08-14", "document_number": "ABCPS1234K"}),
        doc("d2", "marksheet", {"student_name": "ARAV SHARMA", "percentage": "80.20", "marks_obtained": "401.00", "passing_year": "2022"}),
        doc("d5", "income_certificate", {"holder_name": "RAJESH SHARMA", "annual_income": "480000.00"}, belongs="co_applicant"),
        doc("d4", "fee_structure", {"institution": "Northfield Institute of Technology", "course": "B.Tech Computer Science and Engineering", "total_expenses": "900000.00", "tuition_fee": "800000.00"}),
    ]
    out = {f.code: f for f in cross_validate(FORM, docs) if f.status != "pass"}
    assert out["dob_mismatch"].severity == "high" and out["dob_mismatch"].value_a == "2004-03-14" and out["dob_mismatch"].value_b == "2004-08-14"
    assert out["name_minor_variation"].severity == "medium"
    assert out["academic_score_mismatch"].severity == "high"
    assert out["income_mismatch"].severity == "high"
    assert out["requested_exceeds_costs"].severity == "high"
    for f in out.values():
        assert f.source_a and f.source_b and f.explanation and f.suggested_action


def test_cross_validation_consistent_set_has_no_discrepancies():
    assert all(f.status == "pass" for f in cross_validate(FORM, FULL_SET))


def test_decision_rules():
    base = dict(findings=[], flags=[], documents=FULL_SET, confidence=0.9, completeness_summary={"required_total": 6, "required_satisfied": 6})
    assert decide_status(pipeline_complete=True, **base)[0] == "PASS"
    # AI failure / incomplete pipeline must never PASS
    assert decide_status(pipeline_complete=False, **base)[0] == "REVIEW"
    blocking = Finding("completeness", "missing_mandatory_document", "Missing", "fail", "high", blocks_completeness=True)
    assert decide_status(pipeline_complete=True, **{**base, "findings": [blocking]})[0] == "INCOMPLETE"
    assert decide_status(pipeline_complete=True, **{**base, "confidence": 0.3})[0] == "REVIEW"
    assert decide_status(pipeline_complete=True, **{**base, "completeness_summary": {"required_total": 0, "required_satisfied": 0}})[0] == "REVIEW"


def test_assess_application_end_to_end_pure():
    out = assess_application(form=FORM, context=CTX, requirements=REQUIREMENTS, documents=FULL_SET, texts={}, stage_status=STAGES_OK)
    assert out.status == "PASS" and out.pipeline_complete
    failed = FULL_SET[:4] + [doc("d5", "income_certificate", {}, belongs="co_applicant", ok=False)]
    out = assess_application(form=FORM, context=CTX, requirements=REQUIREMENTS, documents=failed, texts={}, stage_status={**STAGES_OK, "ocr": "failed"})
    assert out.status == "REVIEW" and not out.pipeline_complete


def test_anomaly_screening_flags_editing_software_and_missing_pages():
    d = doc("d3", "admission_letter", {"letter_date": "2099-01-01"}, metadata={"format": "pdf", "producer": "Adobe Photoshop 25.0"})
    out = assess_application(form=FORM, context=CTX, requirements=REQUIREMENTS, documents=FULL_SET[:2] + [d] + FULL_SET[3:],
                             texts={"d3": "Page 1 of 3"}, stage_status=STAGES_OK)
    types = {f.flag_type for f in out.flags}
    assert {"editing_software_metadata", "missing_pages", "future_dated"} <= types
    assert out.status == "REVIEW"
