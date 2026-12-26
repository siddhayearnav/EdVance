"""Administration: users, loan managers, loan products, document checklist, validation rules,
institutions, audit logs and system monitoring."""
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.applications.serializers import jv, row
from app.audit.service import record_audit
from app.auth.password_reset import void_reset_links
from app.auth.router import validate_password_strength
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import require_admin, require_staff
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.security import hash_password
from app.eligibility.engine import METRIC_CATALOG, OPERATORS
from app.models import (
    Application,
    ApplicationAssignment,
    AuditLog,
    Course,
    DocumentVersion,
    Institution,
    LoanManager,
    LoanProduct,
    LoanRequirement,
    QualityCheckReport,
    Role,
    Student,
    User,
    UserSession,
    ValidationRule,
)
from app.models.enums import DocumentType, RoleName
from app.quality_check.service import lock_assignments

router = APIRouter(prefix="/admin", tags=["admin"])
DOC_TYPES = [t.value for t in DocumentType if t != DocumentType.UNKNOWN]


# ------------------------------------------------------------------ users

USER_FIELDS = ["id", "email", "full_name", "phone", "is_active", "last_login_at", "created_at"]


def _user_out(db: Session, u: User) -> dict:
    d = row(u, USER_FIELDS)
    d["role"] = u.role_name
    if u.role_name == RoleName.LOAN_MANAGER and u.loan_manager:
        d["manager"] = row(u.loan_manager, ["id", "employee_code", "branch", "max_active_assignments", "can_record_decisions", "is_available"])
    return d


@router.get("/users")
def list_users(role: str | None = None, q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
               admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(User).join(Role)
    if role:
        stmt = stmt.where(Role.name == role)
    if q:
        stmt = stmt.where(or_(User.email.ilike(f"%{q}%"), User.full_name.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    users = db.scalars(stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"items": [_user_out(db, u) for u in users], "total": total, "page": page, "page_size": page_size}


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(None, pattern=r"^\+?[0-9 \-]{7,20}$")
    password: str = Field(max_length=128)
    role: Literal["student", "loan_manager", "admin"]
    employee_code: str | None = Field(None, max_length=32)
    branch: str | None = Field(None, max_length=120)
    can_record_decisions: bool = False
    max_active_assignments: int = Field(25, ge=1, le=500)

    _pw = field_validator("password")(validate_password_strength)


@router.post("/users", status_code=201)
def create_user(body: UserCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(func.lower(User.email) == body.email.lower())):
        raise Conflict("An account with this email already exists")
    role = db.scalar(select(Role).where(Role.name == body.role))
    u = User(email=body.email.lower(), full_name=body.full_name, phone=body.phone, password_hash=hash_password(body.password), role_id=role.id)
    db.add(u)
    db.flush()
    if body.role == "student":
        db.add(Student(user_id=u.id))
    elif body.role == "loan_manager":
        if not body.employee_code:
            raise BadRequest("employee_code is required for loan managers")
        db.add(LoanManager(user_id=u.id, employee_code=body.employee_code, branch=body.branch, can_record_decisions=body.can_record_decisions,
                           max_active_assignments=body.max_active_assignments))
    record_audit(db, actor=admin, action="admin.user_create", entity_type="user", entity_id=u.id, details={"email": u.email, "role": body.role}, request=request)
    db.commit()
    db.refresh(u)
    return _user_out(db, u)


class UserUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=200)
    phone: str | None = Field(None, pattern=r"^\+?[0-9 \-]{7,20}$")
    is_active: bool | None = None
    new_password: str | None = Field(None, max_length=128)

    @field_validator("new_password")
    @classmethod
    def pw(cls, v):
        return validate_password_strength(v) if v else v


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserUpdate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise NotFound("User not found")
    if u.id == admin.id and body.is_active is False:
        raise BadRequest("You cannot deactivate your own account")
    changes: dict[str, Any] = {}
    for k in ("full_name", "phone", "is_active"):
        v = getattr(body, k)
        if v is not None and v != getattr(u, k):
            changes[k] = {"from": getattr(u, k), "to": v}
            setattr(u, k, v)
    if body.new_password:
        u.password_hash = hash_password(body.new_password)
        changes["password"] = "reset"
        void_reset_links(db, u.id)
    if body.is_active is False or body.new_password:
        for s in db.scalars(select(UserSession).where(UserSession.user_id == u.id, UserSession.revoked_at.is_(None))):
            s.revoked_at = datetime.now(timezone.utc)
    if body.is_active is False and u.loan_manager is not None:
        # Hand the deactivated manager's open work back to the unassigned queue
        lock_assignments(db)
        released = []
        for a in db.scalars(select(ApplicationAssignment).where(ApplicationAssignment.manager_id == u.loan_manager.id, ApplicationAssignment.is_active.is_(True))):
            a.is_active, a.unassigned_at = False, datetime.now(timezone.utc)
            released.append(str(a.application_id))
        if released:
            changes["released_assignments"] = released
    record_audit(db, actor=admin, action="admin.user_update", entity_type="user", entity_id=u.id, details=changes, request=request)
    db.commit()
    return _user_out(db, u)


# ------------------------------------------------------------------ loan managers


@router.get("/managers")
def list_managers(user: User = Depends(require_staff), db: Session = Depends(get_db)):
    active = func.count(ApplicationAssignment.id).filter(ApplicationAssignment.is_active.is_(True))
    rows_ = db.execute(
        select(LoanManager, User, active.label("active"))
        .join(User, User.id == LoanManager.user_id)
        .outerjoin(ApplicationAssignment, ApplicationAssignment.manager_id == LoanManager.id)
        .group_by(LoanManager.id, User.id)
        .order_by(User.full_name)
    ).all()
    return [
        {**row(m, ["id", "employee_code", "branch", "max_active_assignments", "can_record_decisions", "is_available"]),
         "user_id": str(u.id), "full_name": u.full_name, "email": u.email, "is_active": u.is_active, "active_assignments": n}
        for m, u, n in rows_
    ]


class ManagerUpdate(BaseModel):
    branch: str | None = Field(None, max_length=120)
    max_active_assignments: int | None = Field(None, ge=1, le=500)
    can_record_decisions: bool | None = None
    is_available: bool | None = None


@router.patch("/managers/{manager_id}")
def update_manager(manager_id: uuid.UUID, body: ManagerUpdate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(LoanManager, manager_id)
    if m is None:
        raise NotFound("Loan manager not found")
    changes = {}
    for k, v in body.model_dump(exclude_unset=True).items():
        changes[k] = {"from": jv(getattr(m, k)), "to": v}
        setattr(m, k, v)
    record_audit(db, actor=admin, action="admin.manager_update", entity_type="loan_manager", entity_id=m.id, details=changes, request=request)
    db.commit()
    return row(m, ["id", "employee_code", "branch", "max_active_assignments", "can_record_decisions", "is_available"])


@router.get("/assignments")
def list_assignments(active_only: bool = True, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(ApplicationAssignment, Application).join(Application, Application.id == ApplicationAssignment.application_id)
    if active_only:
        stmt = stmt.where(ApplicationAssignment.is_active.is_(True))
    out = []
    for a, app in db.execute(stmt.order_by(ApplicationAssignment.assigned_at.desc()).limit(500)).all():
        out.append({**row(a, ["id", "application_id", "manager_id", "assigned_at", "unassigned_at", "is_active", "note"]),
                    "manager_name": a.manager.user.full_name, "reference_no": app.reference_no, "application_status": app.status, "applicant_name": app.applicant_name})
    return out


# ------------------------------------------------------------------ loan products

PRODUCT_FIELDS = ["id", "code", "name", "description", "min_amount", "max_amount", "interest_rate", "max_tenure_months", "moratorium_months",
                  "collateral_threshold", "study_location", "is_active", "created_at", "updated_at"]


class ProductIn(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_\-]{2,32}$")
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=2000)
    min_amount: Decimal = Field(ge=0)
    max_amount: Decimal = Field(gt=0)
    interest_rate: Decimal = Field(ge=0, le=40)
    max_tenure_months: int = Field(ge=6, le=360)
    moratorium_months: int = Field(0, ge=0, le=120)
    collateral_threshold: Decimal | None = Field(None, ge=0)
    study_location: Literal["domestic", "abroad", "any"] = "domestic"
    is_active: bool = True


@router.get("/loan-products")
def list_products(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [row(p, PRODUCT_FIELDS) for p in db.scalars(select(LoanProduct).order_by(LoanProduct.name))]


@router.post("/loan-products", status_code=201)
def create_product(body: ProductIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if body.max_amount < body.min_amount:
        raise BadRequest("Maximum amount must be greater than minimum amount")
    p = LoanProduct(**body.model_dump())
    db.add(p)
    db.flush()
    record_audit(db, actor=admin, action="admin.product_create", entity_type="loan_product", entity_id=p.id, details=body.model_dump(), request=request)
    db.commit()
    return row(p, PRODUCT_FIELDS)


@router.put("/loan-products/{product_id}")
def update_product(product_id: uuid.UUID, body: ProductIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    p = db.get(LoanProduct, product_id)
    if p is None:
        raise NotFound("Loan product not found")
    if body.max_amount < body.min_amount:
        raise BadRequest("Maximum amount must be greater than minimum amount")
    before = row(p, PRODUCT_FIELDS)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    record_audit(db, actor=admin, action="admin.product_update", entity_type="loan_product", entity_id=p.id, details={"before": before, "after": body.model_dump()}, request=request)
    db.commit()
    return row(p, PRODUCT_FIELDS)


# ------------------------------------------------------------------ document checklist

REQ_FIELDS = ["id", "loan_product_id", "code", "name", "description", "accepted_types", "level", "condition", "required_fields", "min_count", "max_age_days", "is_active", "sort_order"]


class RequirementIn(BaseModel):
    loan_product_id: uuid.UUID | None = None
    code: str = Field(pattern=r"^[a-z0-9_]{2,64}$")
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=2000)
    accepted_types: list[str] = Field(min_length=1)
    level: Literal["mandatory", "optional", "conditional"]
    condition: dict | None = None
    required_fields: list[str] = Field(default_factory=list)
    min_count: int = Field(1, ge=1, le=12)
    max_age_days: int | None = Field(None, ge=1, le=3650)
    is_active: bool = True
    sort_order: int = 100

    @field_validator("accepted_types")
    @classmethod
    def types_ok(cls, v):
        bad = [t for t in v if t not in DOC_TYPES]
        if bad:
            raise ValueError(f"Unknown document types: {bad}")
        return v

    @field_validator("condition")
    @classmethod
    def cond_ok(cls, v):
        if v is None:
            return v
        def check(c):
            if "all" in c or "any" in c:
                for x in c.get("all", []) + c.get("any", []):
                    check(x)
                return
            if "field" not in c or c.get("op") not in {"eq", "ne", "in", "not_in", "truthy", "falsy", "gt", "gte", "lt", "lte"}:
                raise ValueError("Condition must have 'field' and a valid 'op'")
        check(v)
        return v


@router.get("/requirements")
def list_requirements(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [row(r, REQ_FIELDS) for r in db.scalars(select(LoanRequirement).order_by(LoanRequirement.sort_order, LoanRequirement.name))]


@router.post("/requirements", status_code=201)
def create_requirement(body: RequirementIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if body.level == "conditional" and not body.condition:
        raise BadRequest("Conditional requirements need a condition")
    r = LoanRequirement(**body.model_dump())
    db.add(r)
    db.flush()
    record_audit(db, actor=admin, action="admin.requirement_create", entity_type="loan_requirement", entity_id=r.id, details=body.model_dump(), request=request)
    db.commit()
    return row(r, REQ_FIELDS)


@router.put("/requirements/{req_id}")
def update_requirement(req_id: uuid.UUID, body: RequirementIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(LoanRequirement, req_id)
    if r is None:
        raise NotFound("Requirement not found")
    if body.level == "conditional" and not body.condition:
        raise BadRequest("Conditional requirements need a condition")
    before = row(r, REQ_FIELDS)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    record_audit(db, actor=admin, action="admin.requirement_update", entity_type="loan_requirement", entity_id=r.id, details={"before": before, "after": body.model_dump()}, request=request)
    db.commit()
    return row(r, REQ_FIELDS)


@router.delete("/requirements/{req_id}", status_code=204)
def deactivate_requirement(req_id: uuid.UUID, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(LoanRequirement, req_id)
    if r is None:
        raise NotFound("Requirement not found")
    r.is_active = False  # soft delete keeps historic reports explainable
    record_audit(db, actor=admin, action="admin.requirement_deactivate", entity_type="loan_requirement", entity_id=r.id, request=request)
    db.commit()


# ------------------------------------------------------------------ validation rules

RULE_FIELDS = ["id", "code", "name", "description", "scope", "category", "config", "severity", "loan_product_id", "is_active", "version", "updated_at"]


class RuleIn(BaseModel):
    code: str = Field(pattern=r"^[a-z0-9_]{2,64}$")
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=2000)
    scope: Literal["eligibility", "qc"] = "eligibility"
    category: str = Field(min_length=2, max_length=64)
    config: dict
    severity: Literal["info", "low", "medium", "high", "critical"] = "medium"
    loan_product_id: uuid.UUID | None = None
    is_active: bool = True


def _validate_rule(body: RuleIn) -> None:
    if body.scope == "eligibility":
        if body.config.get("metric") not in METRIC_CATALOG:
            raise BadRequest(f"Unknown metric. Valid metrics: {', '.join(METRIC_CATALOG)}")
        if body.config.get("operator") not in OPERATORS:
            raise BadRequest(f"Unknown operator. Valid operators: {', '.join(sorted(OPERATORS))}")
        if body.config["operator"] not in ("is_true", "is_false") and "value" not in body.config:
            raise BadRequest("A comparison value is required")
        if body.config["operator"] == "between" and not (isinstance(body.config["value"], list) and len(body.config["value"]) == 2):
            raise BadRequest("'between' requires a [min, max] value")


@router.get("/rules")
def list_rules(scope: str | None = None, user: User = Depends(require_staff), db: Session = Depends(get_db)):
    stmt = select(ValidationRule)
    if scope:
        stmt = stmt.where(ValidationRule.scope == scope)
    return [row(r, RULE_FIELDS) for r in db.scalars(stmt.order_by(ValidationRule.scope, ValidationRule.category, ValidationRule.code))]


@router.post("/rules", status_code=201)
def create_rule(body: RuleIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    _validate_rule(body)
    r = ValidationRule(**body.model_dump())
    db.add(r)
    db.flush()
    record_audit(db, actor=admin, action="admin.rule_create", entity_type="validation_rule", entity_id=r.id, details=body.model_dump(), request=request)
    db.commit()
    return row(r, RULE_FIELDS)


@router.put("/rules/{rule_id}")
def update_rule(rule_id: uuid.UUID, body: RuleIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(ValidationRule, rule_id)
    if r is None:
        raise NotFound("Rule not found")
    _validate_rule(body)
    before = row(r, RULE_FIELDS)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    r.version += 1
    record_audit(db, actor=admin, action="admin.rule_update", entity_type="validation_rule", entity_id=r.id, details={"before": before, "after": body.model_dump()}, request=request)
    db.commit()
    return row(r, RULE_FIELDS)


# ------------------------------------------------------------------ institutions & courses


class InstitutionIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    university: str | None = Field(None, max_length=255)
    city: str | None = Field(None, max_length=100)
    country: str = Field("India", max_length=64)
    category: Literal["premier", "standard", "unlisted"] = "standard"
    is_recognized: bool = True


class CourseIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    level: Literal["undergraduate", "postgraduate", "doctoral", "diploma"]
    duration_months: int = Field(ge=1, le=120)
    is_professional: bool = False


@router.post("/institutions", status_code=201)
def create_institution(body: InstitutionIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    i = Institution(**body.model_dump())
    db.add(i)
    db.flush()
    record_audit(db, actor=admin, action="admin.institution_create", entity_type="institution", entity_id=i.id, details=body.model_dump(), request=request)
    db.commit()
    return row(i, ["id", "name", "university", "city", "country", "category", "is_recognized"])


@router.put("/institutions/{inst_id}")
def update_institution(inst_id: uuid.UUID, body: InstitutionIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    i = db.get(Institution, inst_id)
    if i is None:
        raise NotFound("Institution not found")
    for k, v in body.model_dump().items():
        setattr(i, k, v)
    record_audit(db, actor=admin, action="admin.institution_update", entity_type="institution", entity_id=i.id, details=body.model_dump(), request=request)
    db.commit()
    return row(i, ["id", "name", "university", "city", "country", "category", "is_recognized"])


@router.post("/institutions/{inst_id}/courses", status_code=201)
def create_course(inst_id: uuid.UUID, body: CourseIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.get(Institution, inst_id) is None:
        raise NotFound("Institution not found")
    c = Course(institution_id=inst_id, **body.model_dump())
    db.add(c)
    db.flush()
    record_audit(db, actor=admin, action="admin.course_create", entity_type="course", entity_id=c.id, details=body.model_dump(), request=request)
    db.commit()
    return row(c, ["id", "institution_id", "name", "level", "duration_months", "is_professional"])


# ------------------------------------------------------------------ audit logs


@router.get("/audit-logs")
def audit_logs(action: str | None = None, entity_type: str | None = None, entity_id: str | None = None, actor_id: uuid.UUID | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"{action}%"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    logs = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [{**row(l, ["id", "actor_id", "actor_role", "action", "entity_type", "entity_id", "details", "ip_address", "created_at"]),
                   "actor_name": l.actor.full_name if l.actor else "System"} for l in logs],
        "total": total, "page": page, "page_size": page_size,
    }


# ------------------------------------------------------------------ system monitoring


def _queue_health(redis_url: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        import redis

        r = redis.Redis.from_url(redis_url, socket_connect_timeout=1, socket_timeout=1)
        r.ping()
        out["redis"] = {"status": "ok", "queue_length": r.llen("qc")}
    except Exception as e:
        out["redis"] = {"status": "error", "error": str(e)[:200]}
    try:
        from workers.celery_app import celery_app

        replies = celery_app.control.ping(timeout=1.0) or []
        out["workers"] = {"status": "ok" if replies else "none_responding", "count": len(replies), "names": [list(r.keys())[0] for r in replies]}
    except Exception as e:
        out["workers"] = {"status": "error", "error": str(e)[:200]}
    return out


@router.get("/system/health")
def system_health(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    settings = get_settings()
    out: dict[str, Any] = {"checked_at": datetime.now(timezone.utc).isoformat(), "environment": settings.environment, "qc_execution_mode": settings.qc_execution_mode}
    try:
        db.execute(text("SELECT 1"))
        out["database"] = {"status": "ok", "size": db.scalar(text("SELECT pg_size_pretty(pg_database_size(current_database()))"))}
    except Exception as e:  # pragma: no cover
        out["database"] = {"status": "error", "error": str(e)}
    out["redis"] = out["workers"] = {"status": "not_used"}
    if settings.qc_execution_mode == "celery":
        out.update(_queue_health(settings.redis_url))
    tess = shutil.which(settings.tesseract_cmd or "tesseract")
    if tess:
        try:
            ver = subprocess.run([tess, "--version"], capture_output=True, text=True, timeout=5).stdout.splitlines()[0]
        except Exception:
            ver = "unknown"
        out["ocr"] = {"status": "ok", "engine": settings.ocr_engine, "tesseract": ver}
        try:
            installed = subprocess.run([tess, "--list-langs"], capture_output=True, text=True, timeout=5).stdout.split()
            missing = [lang for lang in settings.ocr_languages.split("+") if lang not in installed]
        except Exception:
            missing = []
        if missing:
            out["ocr"].update(status="degraded", error=f"Tesseract language packs not installed: {', '.join(missing)}")
    else:
        out["ocr"] = {"status": "error", "engine": settings.ocr_engine, "error": "tesseract binary not found"}
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    reports = db.scalars(select(QualityCheckReport).where(QualityCheckReport.queued_at >= since)).all()
    durations = [(r.completed_at - r.queued_at).total_seconds() for r in reports if r.completed_at]
    out["qc_last_24h"] = {
        "runs": len(reports), "completed": len(durations), "in_progress": sum(1 for r in reports if r.status == "PROCESSING"),
        "pipeline_failures": sum(1 for r in reports if r.completed_at and not r.pipeline_complete),
        "avg_seconds": round(sum(durations) / len(durations), 2) if durations else None, "max_seconds": round(max(durations), 2) if durations else None,
    }
    out["documents"] = {
        "versions": db.scalar(select(func.count()).select_from(DocumentVersion)),
        "failed": db.scalar(select(func.count()).select_from(DocumentVersion).where(DocumentVersion.processing_status == "failed")),
        "pending": db.scalar(select(func.count()).select_from(DocumentVersion).where(DocumentVersion.processing_status.in_(["pending", "processing"]))),
        "stored_bytes": int(db.scalar(select(func.coalesce(func.sum(DocumentVersion.size_bytes), 0))) or 0),
    }
    out["users"] = dict(db.execute(select(Role.name, func.count(User.id)).join(User, User.role_id == Role.id).group_by(Role.name)).all())
    out["active_sessions"] = db.scalar(select(func.count()).select_from(UserSession).where(UserSession.revoked_at.is_(None), UserSession.expires_at > datetime.now(timezone.utc)))
    return out
