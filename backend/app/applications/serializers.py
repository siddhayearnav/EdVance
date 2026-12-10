"""Plain-dict serializers (keeps response shaping in one place)."""
from datetime import date, datetime
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Application,
    ApplicationAssignment,
    Document,
    DocumentVersion,
    ExtractedDocumentData,
    QualityCheckReport,
)
from app.models.enums import DOCUMENT_TYPE_LABELS


def jv(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def row(obj, fields: list[str]) -> dict:
    return {f: jv(getattr(obj, f)) for f in fields}


APP_FIELDS = [
    "id", "reference_no", "status", "qc_status", "current_step", "requested_amount", "tenure_months", "loan_purpose",
    "loan_product_id", "applicant_name", "applicant_dob", "applicant_gender", "applicant_phone", "applicant_address",
    "applicant_city", "applicant_state", "applicant_postal_code", "applicant_pan", "applicant_aadhaar_last4",
    "applicant_passport", "institution_id", "course_id", "institution_name", "university_name", "course_name",
    "course_level", "course_duration_months", "course_start_date", "study_country", "admission_status",
    "submitted_at", "submission_count", "decided_at", "created_at", "updated_at",
]
ACADEMIC_FIELDS = ["id", "level", "examination", "institution", "board_or_university", "marks_obtained", "max_marks", "percentage", "passing_year"]
COAPP_FIELDS = [
    "id", "full_name", "relationship_to_student", "date_of_birth", "occupation_type", "employer_name", "annual_income",
    "existing_monthly_emi", "phone", "email", "pan_number", "is_primary",
]
FIN_FIELDS = [
    "tuition_fee", "living_expenses", "other_expenses", "total_course_cost", "own_contribution", "scholarship_amount",
    "family_annual_income", "existing_liabilities", "existing_monthly_emi", "collateral_offered", "collateral_type",
    "collateral_value", "credit_check_consent", "credit_score",
]
VERSION_FIELDS = [
    "id", "version_no", "original_filename", "mime_type", "size_bytes", "sha256", "page_count", "uploaded_at",
    "processing_status", "processing_error", "processed_at", "ocr_engine", "ocr_confidence", "replacement_reason",
]
FIELD_FIELDS = ["id", "field_name", "value", "normalized_value", "confidence", "source_page", "status", "evidence", "original_value", "updated_at"]


def serialize_field(f: ExtractedDocumentData) -> dict:
    return row(f, FIELD_FIELDS)


def serialize_version(v: DocumentVersion, *, include_fields: bool = False, include_text: bool = False) -> dict:
    d = row(v, VERSION_FIELDS)
    d["classification"] = v.classification
    d["file_metadata"] = v.file_metadata
    if include_fields:
        d["extracted_fields"] = [serialize_field(f) for f in sorted(v.extracted_fields, key=lambda x: x.field_name)]
    if include_text:
        d["ocr_pages"] = v.ocr_pages
    return d


def serialize_document(doc: Document, *, detail: bool = False) -> dict:
    d = row(doc, ["id", "application_id", "declared_type", "detected_type", "classification_confidence", "verified_type", "belongs_to", "status", "current_version_no", "created_at", "updated_at"])
    d["effective_type"] = doc.effective_type
    d["declared_type_label"] = DOCUMENT_TYPE_LABELS.get(doc.declared_type, doc.declared_type)
    d["effective_type_label"] = DOCUMENT_TYPE_LABELS.get(doc.effective_type, doc.effective_type)
    d["type_mismatch"] = bool(doc.detected_type and doc.detected_type not in (doc.declared_type, "unknown") and not doc.verified_type)
    cv = doc.current_version
    d["current_version"] = serialize_version(cv, include_fields=detail, include_text=detail) if cv else None
    if detail:
        d["versions"] = [serialize_version(v) for v in doc.versions]
    return d


def serialize_application_summary(db: Session, app: Application) -> dict:
    d = row(app, ["id", "reference_no", "status", "qc_status", "applicant_name", "institution_name", "course_name", "requested_amount", "submitted_at", "created_at", "updated_at", "current_step"])
    a = db.scalar(select(ApplicationAssignment).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.is_active.is_(True)))
    d["assigned_manager"] = {"id": str(a.manager.id), "name": a.manager.user.full_name} if a else None
    d["document_count"] = len([x for x in app.documents if x.status != "DELETED"])
    return d


def serialize_application(db: Session, app: Application) -> dict:
    d = row(app, APP_FIELDS)
    d["academic_records"] = [row(r, ACADEMIC_FIELDS) for r in app.academic_records]
    d["co_applicants"] = [row(c, COAPP_FIELDS) for c in app.co_applicants]
    d["financial"] = row(app.financial_details, FIN_FIELDS) if app.financial_details else None
    d["documents"] = [serialize_document(doc) for doc in app.documents if doc.status != "DELETED"]
    d["loan_product"] = row(app.loan_product, ["id", "code", "name", "interest_rate", "max_tenure_months", "min_amount", "max_amount"]) if app.loan_product else None
    d["student"] = {"id": str(app.student.id), "user_id": str(app.student.user_id), "email": app.student.user.email, "full_name": app.student.user.full_name}
    a = db.scalar(select(ApplicationAssignment).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.is_active.is_(True)))
    d["assigned_manager"] = {"id": str(a.manager.id), "name": a.manager.user.full_name, "user_id": str(a.manager.user_id)} if a else None
    rep = db.scalar(select(QualityCheckReport).where(QualityCheckReport.application_id == app.id, QualityCheckReport.is_current.is_(True)))
    d["current_qc_report_id"] = str(rep.id) if rep else None
    return d
