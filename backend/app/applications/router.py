import secrets
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.applications.schemas import ApplicationCreate, ApplicationUpdate, ReasonIn
from app.applications.serializers import jv, serialize_application, serialize_application_summary
from ai_engine.normalize import normalize_org
from app.applications.workflow import STUDENT_EDITABLE, STUDENT_WITHDRAWABLE, transition
from app.audit.service import record_audit
from app.core.database import get_db
from app.core.deps import get_current_user, get_manager_profile, get_student_profile, load_application_for_user, require_student
from app.core.errors import Conflict, Unprocessable
from app.models import (
    AcademicRecord,
    Application,
    ApplicationAssignment,
    ApplicationStatusHistory,
    CoApplicant,
    Course,
    FinancialDetails,
    Institution,
    LoanProduct,
    User,
)
from app.models.enums import ApplicationStatus, RoleName
from app.notifications.service import notify
from app.quality_check.service import enqueue_quality_check

router = APIRouter(prefix="/applications", tags=["applications"])


def _reference() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return f"EDV-{datetime.now(timezone.utc):%y%m}-" + "".join(secrets.choice(alphabet) for _ in range(6))


@router.post("", status_code=201)
def create_application(body: ApplicationCreate, request: Request, user: User = Depends(require_student), db: Session = Depends(get_db)):
    student = get_student_profile(db, user)
    open_count = db.scalar(
        select(func.count()).select_from(Application).where(
            Application.student_id == student.id, Application.status.notin_(["SANCTIONED", "REJECTED", "WITHDRAWN"])
        )
    )
    if open_count >= 3:
        raise Conflict("You already have 3 open applications. Complete or withdraw one first.")
    if body.loan_product_id and not db.get(LoanProduct, body.loan_product_id):
        raise Unprocessable("Unknown loan product")
    app = Application(
        reference_no=_reference(),
        student_id=student.id,
        loan_product_id=body.loan_product_id,
        applicant_name=user.full_name,
        applicant_phone=user.phone,
        applicant_dob=student.date_of_birth,
        applicant_gender=student.gender,
        applicant_address=student.address_line,
        applicant_city=student.city,
        applicant_state=student.state,
        applicant_postal_code=student.postal_code,
        applicant_pan=student.pan_number,
        applicant_aadhaar_last4=student.aadhaar_last4,
        applicant_passport=student.passport_number,
    )
    db.add(app)
    db.flush()
    db.add(ApplicationStatusHistory(application_id=app.id, from_status=None, to_status="DRAFT", changed_by=user.id, reason="Application created"))
    record_audit(db, actor=user, action="application.create", entity_type="application", entity_id=app.id, request=request)
    db.commit()
    db.refresh(app)
    return serialize_application(db, app)


@router.get("")
def list_applications(
    status: str | None = None,
    qc_status: str | None = None,
    q: str | None = Query(None, max_length=100),
    assigned: str | None = Query(None, pattern="^(me|unassigned|any)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Application)
    if user.role_name == RoleName.STUDENT:
        stmt = stmt.where(Application.student_id == get_student_profile(db, user).id)
    else:
        stmt = stmt.where(Application.status != "DRAFT")
    if status:
        stmt = stmt.where(Application.status.in_(status.split(",")))
    if qc_status:
        stmt = stmt.where(Application.qc_status.in_(qc_status.split(",")))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Application.reference_no.ilike(like), Application.applicant_name.ilike(like), Application.institution_name.ilike(like), Application.course_name.ilike(like)))
    if assigned and user.role_name != RoleName.STUDENT:
        active = select(ApplicationAssignment.application_id).where(ApplicationAssignment.is_active.is_(True))
        if assigned == "me" and user.role_name == RoleName.LOAN_MANAGER:
            mgr = get_manager_profile(db, user)
            stmt = stmt.where(Application.id.in_(active.where(ApplicationAssignment.manager_id == mgr.id)))
        elif assigned == "unassigned":
            stmt = stmt.where(Application.id.notin_(active))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Application.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [serialize_application_summary(db, a) for a in items], "total": total, "page": page, "page_size": page_size}


@router.get("/{application_id}")
def get_application(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    return serialize_application(db, app)


def _unlink_edited_catalogue_entries(db: Session, app: Application) -> None:
    """Eligibility trusts the linked institution (recognised, premier, ...), so the link must be the one the
    applicant named. Typing another name after choosing from the list means it is not that institution."""
    inst = db.get(Institution, app.institution_id) if app.institution_id else None
    if inst is None or normalize_org(inst.name) != normalize_org(app.institution_name):
        app.institution_id = app.course_id = None
    course = db.get(Course, app.course_id) if app.course_id else None
    if course is None or course.institution_id != app.institution_id or course.name != app.course_name:
        app.course_id = None


def _apply_update(db: Session, app: Application, body: ApplicationUpdate) -> list[str]:
    changed = []
    if body.personal:
        for k, v in body.personal.model_dump(exclude_unset=True).items():
            setattr(app, k, v)
        changed.append("personal")
    if body.course:
        data = body.course.model_dump(exclude_unset=True)
        if data.get("institution_id"):
            inst = db.get(Institution, data["institution_id"])
            if not inst:
                raise Unprocessable("Unknown institution")
            data.setdefault("institution_name", inst.name)
            data.setdefault("university_name", inst.university)
        if data.get("course_id"):
            course = db.get(Course, data["course_id"])
            if not course:
                raise Unprocessable("Unknown course")
            data.setdefault("course_name", course.name)
            data.setdefault("course_level", course.level)
            data.setdefault("course_duration_months", course.duration_months)
        for k, v in data.items():
            setattr(app, k, v)
        _unlink_edited_catalogue_entries(db, app)
        changed.append("course")
    if body.loan:
        data = body.loan.model_dump(exclude_unset=True)
        if data.get("loan_product_id") and not db.get(LoanProduct, data["loan_product_id"]):
            raise Unprocessable("Unknown loan product")
        for k, v in data.items():
            setattr(app, k, v)
        changed.append("loan")
    if body.financial:
        fin = app.financial_details or FinancialDetails(application_id=app.id)
        for k, v in body.financial.model_dump(exclude_unset=True).items():
            setattr(fin, k, v)
        parts = [fin.tuition_fee, fin.living_expenses, fin.other_expenses]
        fin.total_course_cost = sum((p for p in parts if p is not None), Decimal("0")) if any(p is not None for p in parts) else None
        if app.financial_details is None:
            db.add(fin)
            app.financial_details = fin
        changed.append("financial")
    if body.academic_records is not None:
        app.academic_records.clear()
        db.flush()
        for r in body.academic_records:
            app.academic_records.append(AcademicRecord(**r.model_dump()))
        changed.append("academic_records")
    if body.co_applicants is not None:
        app.co_applicants.clear()
        db.flush()
        for i, c in enumerate(body.co_applicants):
            data = c.model_dump()
            data["is_primary"] = i == 0
            app.co_applicants.append(CoApplicant(**data))
        changed.append("co_applicants")
    if body.current_step:
        app.current_step = max(app.current_step, body.current_step) if app.status == "DRAFT" else body.current_step
    return changed


@router.patch("/{application_id}")
def update_application(application_id: uuid.UUID, body: ApplicationUpdate, request: Request, user: User = Depends(require_student), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id, write=True)
    if ApplicationStatus(app.status) not in STUDENT_EDITABLE:
        raise Conflict("This application can no longer be edited")
    changed = _apply_update(db, app, body)
    record_audit(db, actor=user, action="application.update", entity_type="application", entity_id=app.id, details={"sections": changed}, request=request)
    db.commit()
    db.refresh(app)
    return serialize_application(db, app)


def form_completeness_errors(app: Application) -> list[str]:
    """Form-level checks before submission. Document-level completeness is the QC engine's job."""
    missing = []
    required = {
        "applicant_name": "Full name", "applicant_dob": "Date of birth", "applicant_address": "Address",
        "institution_name": "Institution", "course_name": "Course", "course_duration_months": "Course duration",
        "requested_amount": "Requested loan amount",
    }
    for f, label in required.items():
        if getattr(app, f) in (None, ""):
            missing.append(label)
    if not app.academic_records:
        missing.append("At least one academic record")
    if not app.financial_details or app.financial_details.tuition_fee is None:
        missing.append("Tuition fee (financial details)")
    if not app.co_applicants:
        missing.append("Co-applicant details")
    if not [d for d in app.documents if d.status != "DELETED"]:
        missing.append("At least one uploaded document")
    return missing


@router.post("/{application_id}/submit")
def submit_application(application_id: uuid.UUID, request: Request, user: User = Depends(require_student), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id, write=True)
    if ApplicationStatus(app.status) not in STUDENT_EDITABLE:
        raise Conflict("This application has already been submitted")
    missing = form_completeness_errors(app)
    if missing:
        raise Unprocessable("Please complete the required information before submitting", details={"missing": missing})
    is_resubmission = app.status == ApplicationStatus.INCOMPLETE
    transition(db, app, ApplicationStatus.SUBMITTED, actor=user, reason="Resubmitted by student" if is_resubmission else "Submitted by student")
    app.submitted_at = datetime.now(timezone.utc)
    app.submission_count += 1
    app.current_step = 7
    record_audit(db, actor=user, action="application.submit", entity_type="application", entity_id=app.id, details={"resubmission": is_resubmission}, request=request)
    db.commit()
    enqueue_quality_check(db, app.id, triggered_by=user, reason="resubmission" if is_resubmission else "submission")
    db.refresh(app)
    return serialize_application(db, app)


@router.post("/{application_id}/withdraw")
def withdraw_application(application_id: uuid.UUID, body: ReasonIn, request: Request, user: User = Depends(require_student), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id, write=True)
    status = ApplicationStatus(app.status)
    if status == ApplicationStatus.PROCESSING:
        raise Conflict("Your documents are being checked right now. You can withdraw once the check finishes.")
    if status not in STUDENT_WITHDRAWABLE:
        raise Conflict("This application can no longer be withdrawn")
    transition(db, app, ApplicationStatus.WITHDRAWN, actor=user, reason=body.reason)
    now = datetime.now(timezone.utc)
    for a in db.scalars(select(ApplicationAssignment).where(ApplicationAssignment.application_id == app.id, ApplicationAssignment.is_active.is_(True))):
        a.is_active, a.unassigned_at = False, now
        notify(db, a.manager.user_id, "Application withdrawn", f"{app.reference_no} was withdrawn by the applicant.", category="info",
               link=f"/manager/applications/{app.id}", application_id=app.id)
    record_audit(db, actor=user, action="application.withdraw", entity_type="application", entity_id=app.id, details={"reason": body.reason}, request=request)
    db.commit()
    return serialize_application(db, app)


@router.get("/{application_id}/history")
def application_history(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    rows = db.scalars(select(ApplicationStatusHistory).where(ApplicationStatusHistory.application_id == app.id).order_by(ApplicationStatusHistory.created_at)).all()
    if user.role_name == RoleName.STUDENT:
        # The credit assessment and the officer's internal notes are not shown to applicants
        public = {"ELIGIBILITY_ASSESSED": "Eligibility assessed", "QC_CLEARED": "Document checks completed"}
        for r in rows:
            db.expunge(r)
            r.reason = public.get(r.to_status, r.reason)
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_([r.changed_by for r in rows if r.changed_by])))}
    return [
        {"id": str(r.id), "from_status": r.from_status, "to_status": r.to_status, "reason": r.reason, "changed_by": names.get(r.changed_by), "created_at": jv(r.created_at)}
        for r in rows
    ]
