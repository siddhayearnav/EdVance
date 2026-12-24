import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.applications.serializers import jv, row
from app.applications.workflow import transition
from app.audit.service import record_audit
from app.core.database import get_db
from app.core.deps import get_current_user, load_application_for_user, require_manager, require_staff
from app.core.errors import Conflict, NotFound, Unprocessable
from app.models import Application, QualityCheckReport, RiskFlag, User, ValidationResult
from app.models.enums import ApplicationStatus, RoleName
from app.notifications.service import notify
from app.quality_check.service import enqueue_quality_check, recover_stale_run

router = APIRouter(tags=["quality-check"])

RESULT_FIELDS = [
    "id", "category", "code", "title", "status", "severity", "field_name", "value_a", "source_a", "value_b", "source_b", "document_ids",
    "explanation", "suggested_action", "similarity", "requires_manual_review", "resolution", "resolution_reason", "resolved_at", "created_at",
]
FLAG_FIELDS = ["id", "document_id", "flag_type", "severity", "description", "evidence", "status", "review_reason", "reviewed_at", "created_at"]
REPORT_FIELDS = [
    "id", "application_id", "run_number", "status", "is_current", "pipeline_complete", "stage_status", "summary", "overall_confidence",
    "status_reasons", "trigger_reason", "queued_at", "started_at", "completed_at", "error", "resolved_at", "resolution_note",
]


def _for_student(result: dict) -> dict:
    """What the applicant should fix, without how the officer judged it."""
    return {k: v for k, v in result.items() if k not in ("resolution", "resolution_reason", "resolved_at", "resolved_by", "requires_manual_review")}


def serialize_report(db: Session, report: QualityCheckReport, *, for_student: bool = False) -> dict:
    d = row(report, REPORT_FIELDS)
    names = {}
    ids = {r.resolved_by for r in report.results if r.resolved_by} | {f.reviewed_by for f in report.risk_flags if f.reviewed_by}
    if report.resolved_by:
        ids.add(report.resolved_by)
    if ids:
        names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(ids)))}
    d["resolved_by"] = names.get(report.resolved_by)
    results = []
    for r in report.results:
        x = row(r, RESULT_FIELDS)
        x["resolved_by"] = names.get(r.resolved_by)
        results.append(x)
    if for_student:
        # Students see what they need to fix, not internal screening details
        d["results"] = [_for_student(r) for r in results if r["category"] in ("completeness", "cross_validation") and r["status"] != "pass"]
        d["status_reasons"] = [r["title"] for r in d["results"]]
        d["resolved_by"] = d["resolution_note"] = d["overall_confidence"] = None
        d["risk_flags"] = []
        d["error"] = None
        d["summary"] = {k: v for k, v in (report.summary or {}).items() if k in ("documents_missing", "checklist", "disclaimer")}
    else:
        d["results"] = results
        flags = []
        for f in report.risk_flags:
            x = row(f, FLAG_FIELDS)
            x["reviewed_by"] = names.get(f.reviewed_by)
            flags.append(x)
        d["risk_flags"] = flags
    d["processing_seconds"] = (report.completed_at - report.queued_at).total_seconds() if report.completed_at and report.queued_at else None
    return d


def _current_report(db: Session, application_id: uuid.UUID) -> QualityCheckReport | None:
    return db.scalar(select(QualityCheckReport).where(QualityCheckReport.application_id == application_id, QualityCheckReport.is_current.is_(True)))


@router.post("/applications/{application_id}/qc/start", status_code=202)
def start_qc(application_id: uuid.UUID, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id, write=True)
    if app.status == "PROCESSING":
        recover_stale_run(db, app)  # raises Conflict if the run is still live
        app = db.get(Application, app.id)
    if app.status not in ("SUBMITTED", "MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED"):
        raise Conflict(f"Quality check cannot be started while the application is {app.status}")
    record_audit(db, actor=user, action="qc.manual_start", entity_type="application", entity_id=app.id, request=request)
    db.commit()
    report = enqueue_quality_check(db, app.id, triggered_by=user, reason="manual_rerun")
    return {"report_id": str(report.id), "status": report.status}


@router.get("/applications/{application_id}/qc/status")
def qc_status(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    rep = _current_report(db, app.id)
    return {
        "application_status": app.status, "qc_status": app.qc_status,
        "report": None if rep is None else {"id": str(rep.id), "run_number": rep.run_number, "status": rep.status, "stage_status": rep.stage_status,
                                            "queued_at": jv(rep.queued_at), "started_at": jv(rep.started_at), "completed_at": jv(rep.completed_at)},
    }


@router.get("/applications/{application_id}/qc/report")
def qc_report(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    rep = _current_report(db, app.id)
    if rep is None:
        raise NotFound("No quality check has been run for this application yet")
    return serialize_report(db, rep, for_student=user.role_name == RoleName.STUDENT)


@router.get("/applications/{application_id}/qc/reports")
def qc_report_history(application_id: uuid.UUID, user: User = Depends(require_staff), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    reps = db.scalars(select(QualityCheckReport).where(QualityCheckReport.application_id == app.id).order_by(QualityCheckReport.run_number.desc())).all()
    return [row(r, ["id", "run_number", "status", "is_current", "pipeline_complete", "trigger_reason", "queued_at", "completed_at", "overall_confidence"]) for r in reps]


@router.get("/qc/reports/{report_id}")
def qc_report_by_id(report_id: uuid.UUID, user: User = Depends(require_staff), db: Session = Depends(get_db)):
    rep = db.get(QualityCheckReport, report_id)
    if rep is None:
        raise NotFound("Report not found")
    load_application_for_user(db, user, rep.application_id)
    return serialize_report(db, rep)


@router.get("/applications/{application_id}/qc/discrepancies")
def qc_discrepancies(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    rep = _current_report(db, app.id)
    if rep is None:
        return []
    found = [row(r, RESULT_FIELDS) for r in rep.results if r.category == "cross_validation" and r.status != "pass"]
    return [_for_student(r) for r in found] if user.role_name == RoleName.STUDENT else found


class ResolveIn(BaseModel):
    resolution: Literal["confirmed", "overridden"]  # confirmed = finding is valid; overridden = finding dismissed by reviewer
    reason: str = Field(min_length=5, max_length=2000)


@router.post("/qc/results/{result_id}/resolve")
def resolve_result(result_id: uuid.UUID, body: ResolveIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    res = db.get(ValidationResult, result_id)
    if res is None:
        raise NotFound("Result not found")
    rep = res.report
    app = load_application_for_user(db, user, rep.application_id, write=True)
    if not rep.is_current:
        raise Conflict("This result belongs to an outdated report")
    if app.status != ApplicationStatus.MANUAL_REVIEW.value:
        raise Conflict("Findings can only be resolved while the application is in manual review")
    prev = res.resolution
    res.resolution, res.resolution_reason, res.resolved_by, res.resolved_at = body.resolution, body.reason, user.id, datetime.now(timezone.utc)
    record_audit(db, actor=user, action="qc.result_resolved", entity_type="validation_result", entity_id=res.id,
                 details={"application_id": str(app.id), "code": res.code, "previous": prev, "resolution": body.resolution, "reason": body.reason}, request=request)
    db.commit()
    return row(res, RESULT_FIELDS)


class FlagReviewIn(BaseModel):
    status: Literal["dismissed", "confirmed"]
    reason: str = Field(min_length=5, max_length=2000)


@router.post("/qc/flags/{flag_id}/review")
def review_flag(flag_id: uuid.UUID, body: FlagReviewIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    flag = db.get(RiskFlag, flag_id)
    if flag is None:
        raise NotFound("Flag not found")
    app = load_application_for_user(db, user, flag.application_id, write=True)
    if app.status != ApplicationStatus.MANUAL_REVIEW.value:
        raise Conflict("Flags can only be reviewed while the application is in manual review")
    flag.status, flag.review_reason, flag.reviewed_by, flag.reviewed_at = body.status, body.reason, user.id, datetime.now(timezone.utc)
    record_audit(db, actor=user, action="qc.flag_reviewed", entity_type="risk_flag", entity_id=flag.id,
                 details={"application_id": str(app.id), "flag_type": flag.flag_type, "status": body.status, "reason": body.reason}, request=request)
    db.commit()
    return row(flag, FLAG_FIELDS)


class CompleteReviewIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


def outstanding_items(rep: QualityCheckReport) -> dict:
    results = [r for r in rep.results if r.requires_manual_review and r.resolution is None]
    flags = [f for f in rep.risk_flags if f.status == "open"]
    return {"results": [str(r.id) for r in results], "flags": [str(f.id) for f in flags]}


@router.post("/applications/{application_id}/qc/complete-review")
def complete_review(application_id: uuid.UUID, body: CompleteReviewIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Manager confirms all REVIEW items were verified; the application proceeds to eligibility assessment."""
    app = load_application_for_user(db, user, application_id, write=True)
    if app.status != ApplicationStatus.MANUAL_REVIEW.value:
        raise Conflict("Application is not in manual review")
    rep = _current_report(db, app.id)
    if rep is None or rep.status == "PROCESSING":
        raise Conflict("Quality check has not completed")
    if not rep.pipeline_complete:
        raise Conflict("Automated processing did not complete. Reprocess the failed documents or verify each one manually (mark it verified) and re-run the quality check before clearing.")
    pending = outstanding_items(rep)
    if pending["results"] or pending["flags"]:
        raise Unprocessable("Resolve all manual-review findings and anomaly flags first", details=pending)
    confirmed_blockers = [r for r in rep.results if r.requires_manual_review and r.resolution == "confirmed" and r.severity in ("high", "critical")]
    if confirmed_blockers:
        raise Unprocessable("High-severity findings were confirmed as valid. Request corrected documents instead of clearing.",
                            details={"results": [str(r.id) for r in confirmed_blockers]})
    rep.resolved_at, rep.resolved_by, rep.resolution_note = datetime.now(timezone.utc), user.id, body.reason
    transition(db, app, ApplicationStatus.QC_CLEARED, actor=user, reason=f"Manual review completed: {body.reason}")
    notify(db, app.student.user_id, "Review completed", f"A loan officer completed the document review for {app.reference_no}. It now moves to eligibility assessment.",
           category="success", link=f"/student/applications/{app.id}", application_id=app.id)
    record_audit(db, actor=user, action="qc.review_completed", entity_type="application", entity_id=app.id, details={"report_id": str(rep.id), "reason": body.reason}, request=request)
    db.commit()
    return serialize_report(db, rep)
