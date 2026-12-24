"""Loan manager workflows: assignment, document verification, document requests and lending decisions."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai_engine.normalize import iso_date, mask_aadhaar, normalize_name, parse_amount
from app.applications.schemas import Money
from app.applications.serializers import jv, row, serialize_application, serialize_document, serialize_field
from app.applications.workflow import transition
from app.audit.service import record_audit
from app.core.database import get_db
from app.core.deps import get_current_user, get_manager_profile, load_application_for_user, require_manager, require_staff
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.managers.repayment import build_repayment_plan, first_payment_date
from app.models import (
    Application,
    ApplicationAssignment,
    Disbursement,
    Document,
    DocumentVerificationResult,
    EligibilityAssessment,
    ExtractedDocumentData,
    LoanManager,
    LoanSanction,
    User,
)
from app.models.enums import DOCUMENT_TYPE_LABELS, ApplicationStatus, DocumentType, RoleName
from app.notifications.service import notify
from app.quality_check.service import lock_assignments

router = APIRouter(tags=["loan-managers"])


# ------------------------------------------------------------------ assignment


class AssignIn(BaseModel):
    manager_id: uuid.UUID | None = None  # admins must pass it; managers may omit to self-assign
    note: str | None = Field(None, max_length=500)


@router.post("/applications/{application_id}/assign")
def assign_application(application_id: uuid.UUID, body: AssignIn, request: Request, user: User = Depends(require_staff), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    if app.status in ("DRAFT", "SANCTIONED", "REJECTED", "WITHDRAWN"):
        raise Conflict(f"Cannot assign an application in status {app.status}")
    lock_assignments(db)
    if user.role_name == RoleName.LOAN_MANAGER:
        me = get_manager_profile(db, user)
        if body.manager_id and body.manager_id != me.id:
            raise Forbidden("Loan managers can only assign applications to themselves")
        target = me
        current = db.scalar(select(ApplicationAssignment).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.is_active.is_(True)))
        if current and current.manager_id != me.id:
            raise Conflict("This application is already assigned to another manager. Ask an administrator to reassign it.")
    else:
        if not body.manager_id:
            raise BadRequest("manager_id is required")
        target = db.get(LoanManager, body.manager_id)
        if target is None:
            raise NotFound("Loan manager not found")
        if not target.user.is_active:
            raise Conflict("This loan manager's account is deactivated")
    active_count = db.scalar(select(func.count()).select_from(ApplicationAssignment).where(ApplicationAssignment.manager_id == target.id, ApplicationAssignment.is_active.is_(True)))
    if active_count >= target.max_active_assignments:
        raise Conflict("The manager has reached the maximum number of active assignments")
    now = datetime.now(timezone.utc)
    for a in db.scalars(select(ApplicationAssignment).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.is_active.is_(True))):
        if a.manager_id == target.id:
            return serialize_application(db, app)
        a.is_active, a.unassigned_at = False, now
    db.flush()
    db.add(ApplicationAssignment(application_id=app.id, manager_id=target.id, assigned_by=user.id, note=body.note))
    if target.user_id != user.id:
        notify(db, target.user_id, "Application assigned to you", f"{app.reference_no} was assigned to you by {user.full_name}.", category="action_required",
               link=f"/manager/applications/{app.id}", application_id=app.id)
    record_audit(db, actor=user, action="application.assign", entity_type="application", entity_id=app.id, details={"manager_id": str(target.id), "note": body.note}, request=request)
    db.commit()
    return serialize_application(db, app)


# ------------------------------------------------------------------ document verification


def _doc_for_write(db: Session, user: User, document_id: uuid.UUID) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or doc.status == "DELETED":
        raise NotFound("Document not found")
    app = load_application_for_user(db, user, doc.application_id, write=True)
    db.refresh(doc)
    if app.status not in ("MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED"):
        raise Conflict(f"Documents cannot be verified while the application is {app.status}")
    return doc


def _field(db: Session, doc: Document, field_id: uuid.UUID) -> ExtractedDocumentData:
    f = db.get(ExtractedDocumentData, field_id)
    if f is None or f.document_version.document_id != doc.id:
        raise NotFound("Field not found")
    if f.document_version.version_no != doc.current_version_no:
        raise Conflict("This field belongs to an outdated document version")
    return f


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


class CorrectIn(BaseModel):
    value: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=3, max_length=2000)


def _typed_value(doc: Document, field_name: str, value: str) -> str:
    return mask_aadhaar(value.strip()) if doc.effective_type == "aadhaar" else value.strip()


def _normalise_for(field_name: str, value: str) -> str:
    if "date" in field_name:
        return iso_date(value) or value
    if any(k in field_name for k in ("income", "fee", "expenses", "pay", "balance")):
        a = parse_amount(value)
        return str(a) if a is not None else value
    if "name" in field_name:
        return normalize_name(value) or value
    return value


@router.post("/documents/{document_id}/fields/{field_id}/confirm")
def confirm_field(document_id: uuid.UUID, field_id: uuid.UUID, body: ReasonIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    doc = _doc_for_write(db, user, document_id)
    f = _field(db, doc, field_id)
    if f.value is None:
        raise BadRequest("There is no extracted value to confirm. Use correct to enter the value.")
    prev_status = f.status
    f.status = "confirmed"
    db.add(DocumentVerificationResult(document_id=doc.id, document_version_id=f.document_version_id, extracted_field_id=f.id, field_name=f.field_name,
                                      action="confirm_field", previous_value=f.value, corrected_value=f.value, reason=body.reason, reviewer_id=user.id))
    record_audit(db, actor=user, action="document.field_confirmed", entity_type="extracted_field", entity_id=f.id,
                 details={"document_id": str(doc.id), "field": f.field_name, "value": f.value, "previous_status": prev_status, "reason": body.reason}, request=request)
    db.commit()
    return serialize_field(f)


@router.post("/documents/{document_id}/fields/{field_id}/correct")
def correct_field(document_id: uuid.UUID, field_id: uuid.UUID, body: CorrectIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    doc = _doc_for_write(db, user, document_id)
    f = _field(db, doc, field_id)
    previous = f.value
    if f.original_value is None and previous is not None:
        f.original_value = previous
    f.value = _typed_value(doc, f.field_name, body.value)
    f.normalized_value = _normalise_for(f.field_name, f.value)
    f.status = "corrected"
    db.add(DocumentVerificationResult(document_id=doc.id, document_version_id=f.document_version_id, extracted_field_id=f.id, field_name=f.field_name,
                                      action="correct_field", previous_value=previous, corrected_value=f.value, reason=body.reason, reviewer_id=user.id))
    record_audit(db, actor=user, action="document.field_corrected", entity_type="extracted_field", entity_id=f.id,
                 details={"document_id": str(doc.id), "field": f.field_name, "previous": previous, "corrected": f.value, "reason": body.reason}, request=request)
    db.commit()
    return serialize_field(f)


class AddFieldIn(BaseModel):
    field_name: str = Field(pattern=r"^[a-z_]{2,64}$")
    value: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=3, max_length=2000)


@router.post("/documents/{document_id}/fields")
def add_field(document_id: uuid.UUID, body: AddFieldIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Manually enter a field the OCR could not find (recorded as a correction from 'not found')."""
    doc = _doc_for_write(db, user, document_id)
    v = doc.current_version
    f = next((x for x in v.extracted_fields if x.field_name == body.field_name), None)
    if f is None:
        f = ExtractedDocumentData(document_version_id=v.id, field_name=body.field_name, confidence=1.0, status="corrected")
        db.add(f)
    previous = f.value
    f.value = _typed_value(doc, body.field_name, body.value)
    f.normalized_value, f.status, f.confidence = _normalise_for(body.field_name, f.value), "corrected", 1.0
    db.flush()
    db.add(DocumentVerificationResult(document_id=doc.id, document_version_id=v.id, extracted_field_id=f.id, field_name=f.field_name, action="correct_field",
                                      previous_value=previous, corrected_value=f.value, reason=body.reason, reviewer_id=user.id))
    record_audit(db, actor=user, action="document.field_corrected", entity_type="extracted_field", entity_id=f.id,
                 details={"document_id": str(doc.id), "field": f.field_name, "previous": previous, "corrected": f.value, "reason": body.reason}, request=request)
    db.commit()
    return serialize_field(f)


class VerifyIn(BaseModel):
    action: Literal["verify_document", "reject_document", "confirm_type", "flag_discrepancy"]
    verified_type: str | None = None
    field_name: str | None = None
    reason: str = Field(min_length=3, max_length=2000)

    @model_validator(mode="after")
    def need_type(self):
        if self.action == "confirm_type" and self.verified_type not in [t.value for t in DocumentType if t != DocumentType.UNKNOWN]:
            raise ValueError("verified_type must be a valid document type")
        return self


@router.post("/documents/{document_id}/verify")
def verify_document(document_id: uuid.UUID, body: VerifyIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    doc = _doc_for_write(db, user, document_id)
    prev = {"status": doc.status, "type": doc.effective_type}
    if body.action == "verify_document":
        doc.status = "VERIFIED"
        if not doc.verified_type:
            doc.verified_type = doc.effective_type if doc.effective_type != "unknown" else doc.declared_type
    elif body.action == "reject_document":
        doc.status = "NEEDS_REVIEW"
    elif body.action == "confirm_type":
        doc.verified_type = body.verified_type
        # field schema differs per type: mark version for re-extraction on next QC run
        if doc.detected_type != body.verified_type and doc.current_version:
            doc.current_version.processing_status = "pending"
    new = {"status": doc.status, "type": doc.effective_type}
    db.add(DocumentVerificationResult(document_id=doc.id, document_version_id=doc.current_version.id if doc.current_version else None, field_name=body.field_name,
                                      action=body.action, previous_value=str(prev), corrected_value=str(new), reason=body.reason, reviewer_id=user.id))
    record_audit(db, actor=user, action=f"document.{body.action}", entity_type="document", entity_id=doc.id, details={"previous": prev, "new": new, "reason": body.reason}, request=request)
    db.commit()
    db.refresh(doc)
    return serialize_document(doc, detail=True)


@router.post("/documents/{document_id}/request-replacement")
def request_replacement(document_id: uuid.UUID, body: ReasonIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    doc = _doc_for_write(db, user, document_id)
    app = doc.application
    doc.status = "REPLACEMENT_REQUESTED"
    db.add(DocumentVerificationResult(document_id=doc.id, document_version_id=doc.current_version.id if doc.current_version else None, action="request_replacement",
                                      reason=body.reason, reviewer_id=user.id))
    label = DOCUMENT_TYPE_LABELS.get(doc.effective_type, doc.declared_type)
    transition(db, app, ApplicationStatus.INCOMPLETE, actor=user, reason=f"Replacement requested for {label}: {body.reason}")
    notify(db, app.student.user_id, "Replacement document requested", f"Please upload a new {label.lower()}: {body.reason}", category="action_required",
           link=f"/student/applications/{app.id}", application_id=app.id)
    record_audit(db, actor=user, action="document.replacement_requested", entity_type="document", entity_id=doc.id, details={"reason": body.reason}, request=request)
    db.commit()
    return serialize_document(doc, detail=True)


@router.get("/documents/{document_id}/verification-history")
def verification_history(document_id: uuid.UUID, user: User = Depends(require_staff), db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None:
        raise NotFound("Document not found")
    load_application_for_user(db, user, doc.application_id)
    rows = db.scalars(select(DocumentVerificationResult).where(DocumentVerificationResult.document_id == doc.id).order_by(DocumentVerificationResult.created_at.desc())).all()
    return [
        {**row(r, ["id", "field_name", "action", "previous_value", "corrected_value", "reason", "created_at", "reviewer_id"]), "reviewer": r.reviewer.full_name}
        for r in rows
    ]


class RequestDocsIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)
    document_types: list[str] = Field(default_factory=list, max_length=12)


@router.post("/applications/{application_id}/request-documents")
def request_documents(application_id: uuid.UUID, body: RequestDocsIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id, write=True)
    if app.status not in ("MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED"):
        raise Conflict(f"Cannot request documents while the application is {app.status}")
    labels = [DOCUMENT_TYPE_LABELS.get(t, t) for t in body.document_types]
    msg = body.reason + (f" Documents requested: {', '.join(labels)}." if labels else "")
    transition(db, app, ApplicationStatus.INCOMPLETE, actor=user, reason=msg)
    notify(db, app.student.user_id, "Additional documents requested", msg, category="action_required", link=f"/student/applications/{app.id}", application_id=app.id)
    record_audit(db, actor=user, action="application.documents_requested", entity_type="application", entity_id=app.id, details={"reason": body.reason, "types": body.document_types}, request=request)
    db.commit()
    return serialize_application(db, app)


# ------------------------------------------------------------------ decisions


class DecisionIn(BaseModel):
    decision: Literal["SANCTIONED", "REJECTED"]
    sanctioned_amount: Money | None = Field(None, gt=0)
    interest_rate: Decimal | None = Field(None, ge=0, le=40, decimal_places=2)
    tenure_months: int | None = Field(None, ge=6, le=240)
    conditions: str | None = Field(None, max_length=4000)
    reason: str = Field(min_length=10, max_length=4000)

    @model_validator(mode="after")
    def sanction_terms(self):
        if self.decision == "SANCTIONED" and not (self.sanctioned_amount and self.interest_rate is not None and self.tenure_months):
            raise ValueError("Sanctioned amount, interest rate and tenure are required to sanction a loan")
        return self


@router.post("/applications/{application_id}/decision")
def record_decision(application_id: uuid.UUID, body: DecisionIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Final lending decision. Only authorised personnel; never automated."""
    mgr = get_manager_profile(db, user)
    if not mgr.can_record_decisions:
        raise Forbidden("You are not authorised to record lending decisions")
    app = load_application_for_user(db, user, application_id, write=True)
    if app.status != ApplicationStatus.ELIGIBILITY_ASSESSED.value:
        raise Conflict("A decision can only be recorded after an eligibility assessment")
    assessment = db.scalar(select(EligibilityAssessment).where(EligibilityAssessment.application_id == app.id, EligibilityAssessment.is_current.is_(True)))
    corrected_since = db.scalar(select(func.count()).select_from(DocumentVerificationResult).join(Document, Document.id == DocumentVerificationResult.document_id).where(
        Document.application_id == app.id, DocumentVerificationResult.action.in_(["correct_field", "confirm_type"]),
        DocumentVerificationResult.created_at > assessment.created_at)) if assessment else 0
    if body.decision == "SANCTIONED" and corrected_since:
        raise Conflict("Document values were corrected after the eligibility assessment. Run the assessment again before sanctioning.")
    if body.decision == "SANCTIONED":
        product = app.loan_product
        if app.requested_amount is not None and body.sanctioned_amount > app.requested_amount:
            raise BadRequest("Sanctioned amount cannot exceed the amount the student requested")
        if product is not None:
            if body.sanctioned_amount > product.max_amount:
                raise BadRequest("Sanctioned amount exceeds the loan product maximum")
            if body.sanctioned_amount < product.min_amount:
                raise BadRequest("Sanctioned amount is below the loan product minimum")
            if body.tenure_months > product.max_tenure_months:
                raise BadRequest(f"Tenure exceeds the loan product maximum of {product.max_tenure_months} months")
    s = LoanSanction(application_id=app.id, decision=body.decision, sanctioned_amount=body.sanctioned_amount if body.decision == "SANCTIONED" else None,
                     interest_rate=body.interest_rate, tenure_months=body.tenure_months, conditions=body.conditions, reason=body.reason, decided_by=user.id,
                     eligibility_assessment_id=assessment.id if assessment else None)
    db.add(s)
    target = ApplicationStatus.SANCTIONED if body.decision == "SANCTIONED" else ApplicationStatus.REJECTED
    transition(db, app, target, actor=user, reason=body.reason)
    app.decided_at = datetime.now(timezone.utc)
    for a in db.scalars(select(ApplicationAssignment).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.is_active.is_(True))):
        a.is_active, a.unassigned_at = False, datetime.now(timezone.utc)
    title = "Loan sanctioned" if body.decision == "SANCTIONED" else "Loan application decision"
    msg = (f"Your education loan {app.reference_no} has been sanctioned for {body.sanctioned_amount:,.0f}." if body.decision == "SANCTIONED"
           else f"Your application {app.reference_no} was not approved. Reason: {body.reason}")
    notify(db, app.student.user_id, title, msg, category="success" if body.decision == "SANCTIONED" else "warning", link=f"/student/applications/{app.id}", application_id=app.id)
    record_audit(db, actor=user, action="application.decision", entity_type="application", entity_id=app.id,
                 details={"decision": body.decision, "amount": body.sanctioned_amount, "rate": body.interest_rate, "tenure": body.tenure_months, "reason": body.reason}, request=request)
    db.commit()
    return {**row(s, ["id", "decision", "sanctioned_amount", "interest_rate", "tenure_months", "conditions", "reason", "created_at"]), "decided_by": user.full_name}


@router.get("/applications/{application_id}/decision")
def get_decision(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    s = db.scalar(select(LoanSanction).where(LoanSanction.application_id == app.id).order_by(LoanSanction.created_at.desc()))
    if s is None:
        return None
    decider = db.get(User, s.decided_by)
    out = {**row(s, ["id", "decision", "sanctioned_amount", "interest_rate", "tenure_months", "conditions", "reason", "created_at"]), "decided_by": decider.full_name}
    out["disbursements"] = [serialize_disbursement(d) for d in db.scalars(select(Disbursement).where(Disbursement.sanction_id == s.id).order_by(Disbursement.tranche_no))]
    return out


@router.get("/applications/{application_id}/repayment-plan")
def get_repayment_plan(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Estimated monthly plan for an approved loan, or null. Assumes the full approved amount is paid out."""
    app = load_application_for_user(db, user, application_id)
    s = _approved_terms(db, app)
    if s is None:
        return None
    grace = app.loan_product.moratorium_months if app.loan_product else 0
    first = first_payment_date(_india_date(s.created_at), app.course_start_date, app.course_duration_months, grace)
    plan = build_repayment_plan(s.sanctioned_amount, s.interest_rate, s.tenure_months, first)
    installments = [{k: jv(v) for k, v in i.items()} for i in plan.pop("installments")]
    return {**{k: jv(v) for k, v in plan.items()}, "grace_months": grace,
            "starts_after_course": bool(app.course_start_date and app.course_duration_months), "installments": installments}


# ------------------------------------------------------------------ payouts (records only; no money is moved)

INDIA = timezone(timedelta(hours=5, minutes=30))


def _india_date(at: datetime) -> date:
    return at.astimezone(INDIA).date()


def _approved_terms(db: Session, app: Application) -> LoanSanction | None:
    if app.status != ApplicationStatus.SANCTIONED.value:
        return None
    return db.scalar(select(LoanSanction).where(LoanSanction.application_id == app.id, LoanSanction.decision == "SANCTIONED").order_by(LoanSanction.created_at.desc()))


def serialize_disbursement(d: Disbursement) -> dict:
    return {**row(d, ["id", "tranche_no", "amount", "payee", "scheduled_date", "status", "reference"]),
            "paid_on": d.meta.get("paid_on"), "cancel_reason": d.meta.get("cancel_reason")}


def _loan_for_payouts(db: Session, user: User, application_id: uuid.UUID) -> tuple[Application, LoanSanction]:
    """Authorise a payout change and lock the application."""
    mgr = get_manager_profile(db, user)
    if not mgr.can_record_decisions:
        raise Forbidden("You are not authorised to manage disbursements")
    # Row lock: serialises concurrent payout changes so totals, tranche numbers and statuses stay consistent
    app = db.get(Application, application_id, with_for_update=True)
    s = _approved_terms(db, app) if app else None
    if s is None:
        raise Conflict("Disbursements can only be managed for sanctioned loans")
    # Only the manager who sanctioned the loan, or one who was assigned to the application, may manage payouts.
    handled = s.decided_by == user.id or db.scalar(
        select(ApplicationAssignment.id).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.manager_id == mgr.id).limit(1)
    ) is not None
    if not handled:
        raise Forbidden("Only a manager who handled this application can manage its disbursements")
    return app, s


def _scheduled_payout(db: Session, sanction: LoanSanction, disbursement_id: uuid.UUID) -> Disbursement:
    d = db.scalar(select(Disbursement).where(Disbursement.id == disbursement_id, Disbursement.sanction_id == sanction.id))
    if d is None:
        raise NotFound("Payout not found")
    if d.status != "scheduled":
        raise Conflict(f"This payout is already {'paid' if d.status == 'released' else d.status}")
    return d


def _notify_payout(db: Session, app: Application, title: str, message: str, category: str) -> None:
    notify(db, app.student.user_id, title, message, category=category, link=f"/student/applications/{app.id}", application_id=app.id)


class DisbursementIn(BaseModel):
    amount: Money = Field(gt=0)
    payee: str = Field(min_length=2, max_length=255)
    scheduled_date: date
    reference: str | None = Field(None, max_length=64)


@router.post("/applications/{application_id}/disbursements", status_code=201)
def schedule_disbursement(application_id: uuid.UUID, body: DisbursementIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    app, s = _loan_for_payouts(db, user, application_id)
    all_tranches = db.scalars(select(Disbursement).where(Disbursement.sanction_id == s.id)).all()
    existing = [d for d in all_tranches if d.status != "cancelled"]
    if sum((d.amount for d in existing), Decimal(0)) + body.amount > s.sanctioned_amount:
        raise BadRequest("Total disbursements would exceed the sanctioned amount")
    # Numbers are never reused, even after a tranche is cancelled
    next_no = max((d.tranche_no for d in all_tranches), default=0) + 1
    d = Disbursement(sanction_id=s.id, tranche_no=next_no, amount=body.amount, payee=body.payee, scheduled_date=body.scheduled_date, reference=body.reference, recorded_by=user.id)
    db.add(d)
    record_audit(db, actor=user, action="disbursement.schedule", entity_type="application", entity_id=app.id, details={"amount": body.amount, "payee": body.payee}, request=request)
    _notify_payout(db, app, "Payout scheduled", f"Payout {next_no} of Rs {body.amount:,.0f} to {body.payee} is scheduled for {body.scheduled_date:%d %b %Y}.", "info")
    db.commit()
    return serialize_disbursement(d)


class PaidIn(BaseModel):
    paid_on: date
    reference: str | None = Field(None, max_length=64)


@router.post("/applications/{application_id}/disbursements/{disbursement_id}/mark-paid")
def mark_disbursement_paid(application_id: uuid.UUID, disbursement_id: uuid.UUID, body: PaidIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Record that a scheduled payout was made outside EDVANCE."""
    app, s = _loan_for_payouts(db, user, application_id)
    d = _scheduled_payout(db, s, disbursement_id)
    if body.paid_on > _india_date(datetime.now(timezone.utc)):
        raise BadRequest("The paid date cannot be in the future")
    if body.paid_on < _india_date(s.created_at):
        raise BadRequest("The paid date cannot be before the loan was sanctioned")
    d.status, d.reference = "released", body.reference or d.reference
    d.meta = {**d.meta, "paid_on": body.paid_on.isoformat()}
    record_audit(db, actor=user, action="disbursement.paid", entity_type="application", entity_id=app.id,
                 details={"disbursement_id": str(d.id), "tranche_no": d.tranche_no, "amount": d.amount, "paid_on": body.paid_on.isoformat(), "reference": d.reference}, request=request)
    _notify_payout(db, app, "Payout paid", f"Payout {d.tranche_no} of Rs {d.amount:,.0f} was paid to {d.payee} on {body.paid_on:%d %b %Y}.", "success")
    db.commit()
    return serialize_disbursement(d)


@router.post("/applications/{application_id}/disbursements/{disbursement_id}/cancel")
def cancel_disbursement(application_id: uuid.UUID, disbursement_id: uuid.UUID, body: ReasonIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Cancel a scheduled payout. Its amount becomes available to schedule again."""
    app, s = _loan_for_payouts(db, user, application_id)
    d = _scheduled_payout(db, s, disbursement_id)
    d.status = "cancelled"
    d.meta = {**d.meta, "cancel_reason": body.reason}
    record_audit(db, actor=user, action="disbursement.cancel", entity_type="application", entity_id=app.id,
                 details={"disbursement_id": str(d.id), "tranche_no": d.tranche_no, "amount": d.amount, "reason": body.reason}, request=request)
    _notify_payout(db, app, "Payout cancelled", f"Payout {d.tranche_no} of Rs {d.amount:,.0f} to {d.payee} was cancelled. Reason: {body.reason}", "warning")
    db.commit()
    return serialize_disbursement(d)


@router.get("/managers/me/overview")
def manager_overview(user: User = Depends(require_manager), db: Session = Depends(get_db)):
    mgr = get_manager_profile(db, user)
    active_ids = select(ApplicationAssignment.application_id).where(ApplicationAssignment.manager_id == mgr.id, ApplicationAssignment.is_active.is_(True))
    counts = dict(db.execute(select(Application.status, func.count()).where(Application.id.in_(active_ids)).group_by(Application.status)).all())
    unassigned = db.scalar(select(func.count()).select_from(Application).where(
        Application.status.in_(["MANUAL_REVIEW", "QC_CLEARED"]),
        Application.id.notin_(select(ApplicationAssignment.application_id).where(ApplicationAssignment.is_active.is_(True))),
    ))
    return {"manager_id": str(mgr.id), "can_record_decisions": mgr.can_record_decisions, "assigned_by_status": counts,
            "assigned_total": sum(counts.values()), "unassigned_in_queue": unassigned, "max_active_assignments": mgr.max_active_assignments}
