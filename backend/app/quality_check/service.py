"""Persistence/orchestration layer for the Intelligent Quality Check Engine.

`enqueue_quality_check` creates a QC report and hands the job to a Celery worker (or runs it
inline when QC_EXECUTION_MODE=inline). `run_quality_check` is the worker entry point: it processes
every document (OCR -> classification -> extraction), runs the application-level stages from
`ai_engine.pipeline`, stores the report, and moves the application to the next workflow state.
"""
from __future__ import annotations

import logging
import time
import traceback
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from ai_engine.pipeline import assess_application, process_document
from ai_engine.types import DocumentData, ExtractedField
from app.applications.workflow import transition
from app.audit.service import record_audit
from app.core.config import get_settings
from app.core.errors import Conflict
from app.core.database import SessionLocal
from app.core.storage import get_storage
from app.models import (
    Application,
    ApplicationAssignment,
    Document,
    DocumentVersion,
    ExtractedDocumentData,
    LoanManager,
    LoanRequirement,
    QualityCheckReport,
    RiskFlag,
    User,
    ValidationResult,
    ValidationRule,
)
from app.models.enums import DOCUMENT_TYPE_LABELS, ApplicationStatus, QCStatus
from app.notifications.service import notify

log = logging.getLogger("edvance.qc")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ enqueue


def enqueue_quality_check(db: Session, application_id: uuid.UUID, *, triggered_by: User | None, reason: str, force_document_ids: list[str] | None = None) -> QualityCheckReport:
    # Row lock: concurrent enqueues for one application are serialised; the loser then fails the
    # SUBMITTED/PROCESSING transition cleanly instead of racing on run_number or the status.
    app = db.get(Application, application_id, with_for_update=True, populate_existing=True)
    run_number = (db.scalar(select(func.max(QualityCheckReport.run_number)).where(QualityCheckReport.application_id == app.id)) or 0) + 1
    db.execute(update(QualityCheckReport).where(QualityCheckReport.application_id == app.id).values(is_current=False))
    report = QualityCheckReport(application_id=app.id, run_number=run_number, status=QCStatus.PROCESSING.value, is_current=True,
                                triggered_by=triggered_by.id if triggered_by else None, trigger_reason=reason,
                                stage_status={"ingestion": "ok"}, summary={})
    db.add(report)
    if app.status != ApplicationStatus.SUBMITTED.value:
        transition(db, app, ApplicationStatus.SUBMITTED, actor=triggered_by, reason=f"Quality check requested ({reason})")
    transition(db, app, ApplicationStatus.PROCESSING, actor=None, reason="Quality check queued")
    app.qc_status = QCStatus.PROCESSING.value
    record_audit(db, actor=triggered_by, action="qc.enqueue", entity_type="application", entity_id=app.id, details={"run": run_number, "reason": reason})
    db.commit()

    settings = get_settings()
    if settings.qc_execution_mode == "inline":
        run_quality_check(str(report.id), force_document_ids=force_document_ids)
    else:
        try:
            from workers.tasks import run_quality_check_task

            run_quality_check_task.delay(str(report.id), force_document_ids or [])
        except Exception as exc:  # broker unavailable: fail safe -> REVIEW, never PASS
            log.exception("Could not enqueue QC job")
            _fail_report(str(report.id), f"Could not queue background processing: {exc}")
    db.expire_all()
    return db.get(QualityCheckReport, report.id)


# ------------------------------------------------------------------ stuck-run recovery


def recover_stale_run(db: Session, app: Application) -> None:
    """Release an application stuck in PROCESSING after its worker died or hit the hard time limit.

    A run counts as stale once it has been queued/running longer than QC_STALE_AFTER_MINUTES. The
    stale report is failed (application -> MANUAL_REVIEW, never PASS) so QC can be started again.
    Raises Conflict if the current run is still within its time window.
    """
    if app.status != ApplicationStatus.PROCESSING.value:
        return
    settings = get_settings()
    report = db.scalar(select(QualityCheckReport).where(QualityCheckReport.application_id == app.id, QualityCheckReport.is_current.is_(True)))
    if report is not None and report.status == QCStatus.PROCESSING.value:
        since = report.started_at or report.queued_at
        if since is not None and _now() - since < timedelta(minutes=settings.qc_stale_after_minutes):
            raise Conflict("A quality check is still running for this application. Try again once it finishes.")
        db.commit()  # release any row locks held by this session before the separate failure session
        _fail_report(str(report.id), "Processing did not finish (worker stopped or exceeded the time limit); marked stale and released.")
    else:
        # PROCESSING without a running report: just route it to manual review
        transition(db, app, ApplicationStatus.MANUAL_REVIEW, actor=None, reason="Stale processing state released")
        app.qc_status = QCStatus.REVIEW.value
        db.commit()
    db.expire_all()


# ------------------------------------------------------------------ worker entry point


ASSIGNMENT_LOCK_KEY = 7_261_001  # pg advisory lock id for manager workload changes


def lock_assignments(db: Session) -> None:
    """Serialise assignment changes (held until commit) so concurrent workers or requests cannot
    both see spare capacity and push a manager past max_active_assignments."""
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ASSIGNMENT_LOCK_KEY})


def _assign_manager(db: Session, app: Application) -> None:
    lock_assignments(db)
    if db.scalar(select(ApplicationAssignment.id).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.is_active.is_(True))):
        return
    load = (
        select(LoanManager, func.count(ApplicationAssignment.id).label("n"))
        .join(User, User.id == LoanManager.user_id)
        .outerjoin(ApplicationAssignment, (ApplicationAssignment.manager_id == LoanManager.id) & ApplicationAssignment.is_active.is_(True))
        .where(LoanManager.is_available.is_(True), User.is_active.is_(True))
        .group_by(LoanManager.id)
        .order_by("n", LoanManager.created_at)
    )
    for mgr, n in db.execute(load).all():
        if n < mgr.max_active_assignments:
            db.add(ApplicationAssignment(application_id=app.id, manager_id=mgr.id, note="Auto-assigned after quality check"))
            notify(db, mgr.user_id, "New application assigned", f"Application {app.reference_no} was assigned to you.", category="action_required",
                   link=f"/manager/applications/{app.id}", application_id=app.id)
            return


def _document_label(doc: Document, version: DocumentVersion | None) -> str:
    t = DOCUMENT_TYPE_LABELS.get(doc.effective_type if doc.effective_type != "unknown" else doc.declared_type, doc.declared_type)
    return f"{t} ({version.original_filename})" if version else t


def _store_fields(db: Session, version: DocumentVersion, fields: dict[str, ExtractedField]) -> None:
    existing = {f.field_name: f for f in version.extracted_fields}
    for name, f in fields.items():
        row = existing.get(name)
        if row is not None and row.status in ("confirmed", "corrected"):
            continue  # never overwrite human-verified values
        if row is None:
            row = ExtractedDocumentData(document_version_id=version.id, field_name=name)
            db.add(row)
            version.extracted_fields.append(row)
        row.value, row.normalized_value, row.confidence = f.value, f.normalized_value, f.confidence
        row.source_page, row.status, row.evidence, row.original_value = f.source_page, f.status, f.evidence, f.value
    for name, row in existing.items():
        if name not in fields and row.status not in ("confirmed", "corrected"):
            db.delete(row)


def _to_document_data(doc: Document, version: DocumentVersion) -> DocumentData:
    fields = {}
    for r in version.extracted_fields:
        human = r.status in ("confirmed", "corrected")
        fields[r.field_name] = ExtractedField(r.field_name, r.value, r.normalized_value or r.value, 1.0 if human else r.confidence, r.source_page,
                                              "extracted" if human else r.status, r.evidence)
    ok = version.processing_status == "done" or doc.status == "VERIFIED"  # an officer read what the machine could not
    return DocumentData(
        document_id=str(doc.id), label=_document_label(doc, version), declared_type=doc.declared_type, effective_type=doc.effective_type,
        classification_confidence=1.0 if doc.verified_type else (doc.classification_confidence or 0.0), belongs_to=doc.belongs_to,
        sha256=version.sha256, page_count=version.page_count, processing_ok=ok, ocr_confidence=version.ocr_confidence or 0.0,
        text_length=len((version.ocr_text or "").strip()), fields=fields, metadata=version.file_metadata or {},
        uploaded_at=version.uploaded_at.isoformat() if version.uploaded_at else None, manually_verified=doc.status == "VERIFIED",
    )


def build_form(app: Application) -> dict:
    fin = app.financial_details
    return {
        "applicant_name": app.applicant_name,
        "applicant_dob": app.applicant_dob.isoformat() if app.applicant_dob else None,
        "applicant_pan": app.applicant_pan,
        "applicant_aadhaar_last4": app.applicant_aadhaar_last4,
        "institution_name": app.institution_name,
        "course_name": app.course_name,
        "course_duration_months": app.course_duration_months,
        "admission_status": app.admission_status,
        "requested_amount": str(app.requested_amount) if app.requested_amount is not None else None,
        "tuition_fee": str(fin.tuition_fee) if fin and fin.tuition_fee is not None else None,
        "family_annual_income": str(fin.family_annual_income) if fin and fin.family_annual_income is not None else None,
        "academic_records": [
            {"level": r.level, "examination": r.examination, "percentage": str(r.percentage) if r.percentage is not None else None,
             "marks_obtained": str(r.marks_obtained) if r.marks_obtained is not None else None, "passing_year": r.passing_year}
            for r in app.academic_records
        ],
        "co_applicants": [
            {"full_name": c.full_name, "relationship_to_student": c.relationship_to_student, "annual_income": str(c.annual_income) if c.annual_income is not None else None,
             "occupation_type": c.occupation_type}
            for c in app.co_applicants
        ],
    }


def build_context(app: Application) -> dict:
    fin = app.financial_details
    co = app.co_applicants[0] if app.co_applicants else None
    return {
        "study_country": (app.study_country or "India"),
        "studying_abroad": (app.study_country or "India").strip().lower() not in ("india", ""),
        "course_level": app.course_level,
        "requested_amount": float(app.requested_amount) if app.requested_amount is not None else None,
        "collateral_offered": bool(fin and fin.collateral_offered),
        "has_scholarship": bool(fin and fin.scholarship_amount),
        "co_applicant": {"occupation_type": co.occupation_type if co else None, "relationship": co.relationship_to_student if co else None},
        "admission_status": app.admission_status,
    }


def load_requirements(db: Session, app: Application) -> list[dict]:
    rows = db.scalars(select(LoanRequirement).where(
        LoanRequirement.is_active.is_(True),
        (LoanRequirement.loan_product_id.is_(None)) | (LoanRequirement.loan_product_id == app.loan_product_id),
    )).all()
    # product-specific requirement overrides a global one with the same code
    by_code: dict[str, LoanRequirement] = {}
    for r in rows:
        if r.code not in by_code or r.loan_product_id is not None:
            by_code[r.code] = r
    return [
        {"code": r.code, "name": r.name, "accepted_types": r.accepted_types, "level": r.level, "condition": r.condition,
         "required_fields": r.required_fields or [], "min_count": r.min_count, "max_age_days": r.max_age_days, "sort_order": r.sort_order}
        for r in by_code.values()
    ]


def _external_duplicates(db: Session, app: Application, docs: list[tuple[Document, DocumentVersion]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for doc, v in docs:
        if doc.effective_type == "fee_structure":
            continue  # the college gives every student the same sheet
        refs = db.scalars(
            select(Application.reference_no).join(Document, Document.application_id == Application.id).join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .where(DocumentVersion.sha256 == v.sha256, Application.id != app.id, Document.status != "DELETED").distinct()
        ).all()
        if refs:
            out[str(doc.id)] = list(refs)
    return out


def _fail_report(report_id: str, error: str) -> None:
    with SessionLocal() as db:
        report = db.get(QualityCheckReport, uuid.UUID(report_id), with_for_update=True)
        if report is None or not report.is_current or report.status != QCStatus.PROCESSING.value:
            return  # superseded by a newer run or already finalised: never touch the application
        app = db.get(Application, report.application_id)
        report.status = QCStatus.REVIEW.value  # never PASS on failure
        report.pipeline_complete = False
        report.error = error[:4000]
        report.completed_at = _now()
        report.status_reasons = ["Automated processing failed; manual review required.", error[:300]]
        db.add(ValidationResult(report_id=report.id, category="pipeline", code="pipeline_failed", title="Automated processing failed", status="unresolved",
                                severity="high", explanation=error[:2000], suggested_action="Reprocess the application or review the documents manually.",
                                requires_manual_review=True))
        app.qc_status = QCStatus.REVIEW.value
        if app.status == ApplicationStatus.PROCESSING.value:
            transition(db, app, ApplicationStatus.MANUAL_REVIEW, actor=None, reason="Quality check failed - routed to manual review")
            _assign_manager(db, app)
        record_audit(db, actor=None, action="qc.failed", entity_type="application", entity_id=app.id, details={"report_id": report_id, "error": error[:500]})
        db.commit()


def run_quality_check(report_id: str, force_document_ids: list[str] | None = None) -> str:
    """Worker entry point. Returns the final QC status."""
    try:
        return _run(report_id, set(force_document_ids or []))
    except Exception as exc:
        log.exception("QC run %s failed", report_id)
        _fail_report(report_id, f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}")
        return QCStatus.REVIEW.value


def _run(report_id: str, force: set[str]) -> str:
    settings = get_settings()
    storage = get_storage()
    stop_at = time.monotonic() + settings.qc_request_budget_seconds if settings.serverless else None
    with SessionLocal() as db:
        report = db.get(QualityCheckReport, uuid.UUID(report_id))
        if report is None or not report.is_current or report.status != QCStatus.PROCESSING.value:
            # superseded, or already released as stale: a late or re-delivered job must not touch the application
            log.warning("Skipping QC run %s: report is no longer current/processing", report_id)
            return report.status if report else QCStatus.REVIEW.value
        app = db.get(Application, report.application_id)
        report.started_at = _now()
        stage = dict(report.stage_status or {})
        stage.update({"ocr": "ok", "classification": "ok", "extraction": "ok"})
        db.commit()

        active = [(d, d.current_version) for d in app.documents if d.status != "DELETED" and d.current_version is not None]
        texts: dict[str, str] = {}
        for doc, version in active:
            verified = doc.status == "VERIFIED"
            unreadable = verified and version.processing_status == "failed"  # reading it again would only fail again
            needs = (version.processing_status != "done" and not unreadable) or str(doc.id) in force
            if needs:
                if stop_at is not None and time.monotonic() > stop_at:
                    # Documents already read are kept, so running the check again continues from here
                    raise TimeoutError("The documents took too long to read in one go. Run the quality check again to continue.")
                version.processing_status = "processing"
                doc.status = "PROCESSING"
                db.commit()
                try:
                    data = storage.load(version.storage_key)
                    result = process_document(
                        data, version.mime_type, ocr_engine=settings.ocr_engine, dpi=settings.ocr_dpi, tesseract_cmd=settings.tesseract_cmd, ocr_languages=settings.ocr_languages,
                        classification_min_confidence=settings.classification_min_confidence, extraction_min_confidence=settings.extraction_min_confidence,
                        forced_type=doc.verified_type,
                    )
                    version.ocr_engine = result.ocr.engine
                    version.ocr_text = result.ocr.full_text
                    version.ocr_pages = result.ocr.to_json()
                    version.ocr_confidence = result.ocr.mean_confidence
                    version.classification = result.classification.to_json()
                    doc.detected_type = result.classification.doc_type
                    doc.classification_confidence = result.classification.confidence
                    _store_fields(db, version, result.fields)
                    version.processing_status = "done"
                    version.processing_error = None
                    version.processed_at = _now()
                    doc.status = "VERIFIED" if verified else "PROCESSED"
                except Exception as exc:
                    log.exception("Document %s processing failed", doc.id)
                    version.processing_status = "failed"
                    version.processing_error = f"{type(exc).__name__}: {exc}"[:2000]
                    doc.status = "VERIFIED" if verified else "FAILED"
                    if not verified:
                        stage["ocr"] = "failed"
                db.commit()
            texts[str(doc.id)] = version.ocr_text or ""

        db.expire_all()
        app = db.get(Application, report.application_id)
        active = [(d, d.current_version) for d in app.documents if d.status != "DELETED" and d.current_version is not None]
        documents = [_to_document_data(d, v) for d, v in active]
        tol_rule = db.scalar(select(ValidationRule).where(ValidationRule.scope == "qc", ValidationRule.code == "qc_tolerances", ValidationRule.is_active.is_(True)))
        outcome = assess_application(
            form=build_form(app), context=build_context(app), requirements=load_requirements(db, app), documents=documents, texts=texts,
            stage_status=stage, external_duplicates=_external_duplicates(db, app, active), tolerances=tol_rule.config if tol_rule else None, today=date.today(),
        )

        report = db.get(QualityCheckReport, uuid.UUID(report_id), with_for_update=True, populate_existing=True)
        if not report.is_current or report.status != QCStatus.PROCESSING.value:
            log.warning("Discarding QC run %s: it was released or superseded while running", report_id)
            return report.status
        for f in outcome.findings:
            db.add(ValidationResult(
                report_id=report.id, category=f.category, code=f.code, title=f.title[:255], status=f.status, severity=f.severity, field_name=f.field_name,
                value_a=f.value_a, source_a=(f.source_a or None) and f.source_a[:255], value_b=f.value_b, source_b=(f.source_b or None) and f.source_b[:255],
                document_ids=f.document_ids, explanation=f.explanation, suggested_action=f.suggested_action, similarity=f.similarity,
                requires_manual_review=f.requires_manual_review or f.blocks_completeness,
            ))
        for fl in outcome.flags:
            db.add(RiskFlag(application_id=app.id, report_id=report.id, document_id=uuid.UUID(fl.document_id) if fl.document_id else None,
                            flag_type=fl.flag_type, severity=fl.severity, description=fl.description, evidence=fl.evidence))
        for d in documents:
            doc = db.get(Document, uuid.UUID(d.document_id))
            if doc.status == "PROCESSED" and any(set(f.document_ids) & {d.document_id} and (f.requires_manual_review) for f in outcome.findings):
                doc.status = "NEEDS_REVIEW"

        report.status = outcome.status
        report.pipeline_complete = outcome.pipeline_complete
        report.stage_status = outcome.stage_status
        report.summary = outcome.summary
        report.status_reasons = outcome.reasons[:50]
        report.overall_confidence = outcome.overall_confidence
        report.completed_at = _now()
        app.qc_status = outcome.status

        student_user = app.student.user_id
        if outcome.status == "PASS":
            transition(db, app, ApplicationStatus.QC_CLEARED, actor=None, reason="Quality check PASS")
            _assign_manager(db, app)
            notify(db, student_user, "Documents verified", f"Your application {app.reference_no} passed the automated quality check and is moving to eligibility assessment. This is not a loan approval.",
                   category="success", link=f"/student/applications/{app.id}", application_id=app.id)
        elif outcome.status == "INCOMPLETE":
            transition(db, app, ApplicationStatus.INCOMPLETE, actor=None, reason="Quality check INCOMPLETE: " + "; ".join(outcome.reasons[:5]))
            notify(db, student_user, "Action required on your application", "Some required documents or information are missing: " + "; ".join(outcome.reasons[:5]),
                   category="action_required", link=f"/student/applications/{app.id}", application_id=app.id)
        else:
            transition(db, app, ApplicationStatus.MANUAL_REVIEW, actor=None, reason="Quality check REVIEW: manual verification required")
            _assign_manager(db, app)
            notify(db, student_user, "Application under review", f"Your application {app.reference_no} is being reviewed by a loan officer.",
                   category="info", link=f"/student/applications/{app.id}", application_id=app.id)
        record_audit(db, actor=None, action="qc.completed", entity_type="application", entity_id=app.id,
                     details={"report_id": report_id, "status": outcome.status, "pipeline_complete": outcome.pipeline_complete})
        db.commit()
        return outcome.status
