import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.applications.serializers import row
from app.applications.workflow import transition
from app.audit.service import record_audit
from app.core.database import get_db
from app.core.deps import get_current_user, load_application_for_user, require_manager, require_staff
from app.core.errors import Conflict
from app.eligibility.engine import METRIC_CATALOG, OPERATORS, compute_metrics, evaluate_rules, recommended_amount, summarise
from app.models import EligibilityAssessment, User, ValidationRule
from app.models.enums import ApplicationStatus, RoleName

router = APIRouter(tags=["eligibility"])

FIELDS = ["id", "application_id", "outcome", "rule_results", "metrics", "passed_count", "failed_count", "unresolved_count", "recommended_amount", "notes", "is_current", "created_at"]


def serialize(db: Session, a: EligibilityAssessment) -> dict:
    d = row(a, FIELDS)
    u = db.get(User, a.run_by)
    d["run_by"] = u.full_name if u else None
    d["disclaimer"] = "Eligibility assessment is advisory. It is not a loan sanction; only authorised bank personnel can record the final decision."
    return d


def active_rules(db: Session, loan_product_id) -> list[dict]:
    rules = db.scalars(select(ValidationRule).where(
        ValidationRule.scope == "eligibility", ValidationRule.is_active.is_(True),
        (ValidationRule.loan_product_id.is_(None)) | (ValidationRule.loan_product_id == loan_product_id),
    ).order_by(ValidationRule.category, ValidationRule.code)).all()
    return [{"id": str(r.id), "code": r.code, "name": r.name, "category": r.category, "severity": r.severity, "config": r.config, "description": r.description} for r in rules]


class RunIn(BaseModel):
    notes: str | None = Field(None, max_length=2000)


@router.post("/applications/{application_id}/eligibility/run", status_code=201)
def run_assessment(application_id: uuid.UUID, body: RunIn, request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id, write=True)
    if app.status not in (ApplicationStatus.QC_CLEARED.value, ApplicationStatus.ELIGIBILITY_ASSESSED.value):
        raise Conflict("Eligibility can only be assessed after the quality check is cleared (PASS or manually resolved)")
    rules = active_rules(db, app.loan_product_id)
    if not rules:
        raise Conflict("No active eligibility rules are configured. An administrator must configure rules first.")
    metrics = compute_metrics(app, app.loan_product)
    results = evaluate_rules(rules, metrics)
    outcome, p, f, u = summarise(results)
    db.execute(update(EligibilityAssessment).where(EligibilityAssessment.application_id == app.id).values(is_current=False))
    a = EligibilityAssessment(
        application_id=app.id, run_by=user.id, outcome=outcome, rule_results=results,
        metrics={k: {"value": v.value, "source": v.source, "label": METRIC_CATALOG[k]["label"], "unit": METRIC_CATALOG[k]["unit"]} for k, v in metrics.items()},
        passed_count=p, failed_count=f, unresolved_count=u, recommended_amount=recommended_amount(app, app.loan_product, metrics), notes=body.notes, is_current=True,
    )
    db.add(a)
    transition(db, app, ApplicationStatus.ELIGIBILITY_ASSESSED, actor=user, reason=f"Eligibility assessed: {outcome}")
    record_audit(db, actor=user, action="eligibility.run", entity_type="application", entity_id=app.id, details={"outcome": outcome, "passed": p, "failed": f, "unresolved": u}, request=request)
    db.commit()
    return serialize(db, a)


@router.get("/applications/{application_id}/eligibility")
def get_assessment(application_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = load_application_for_user(db, user, application_id)
    rows = db.scalars(select(EligibilityAssessment).where(EligibilityAssessment.application_id == app.id).order_by(EligibilityAssessment.created_at.desc())).all()
    if user.role_name == RoleName.STUDENT:
        return {"current": None, "history": []}  # internal credit assessment is not shown to applicants
    return {"current": serialize(db, rows[0]) if rows else None, "history": [serialize(db, r) for r in rows[1:]]}


@router.get("/eligibility/metrics")
def list_metrics(user: User = Depends(require_staff)):
    return {"metrics": [{"key": k, **v} for k, v in METRIC_CATALOG.items()], "operators": sorted(OPERATORS)}
