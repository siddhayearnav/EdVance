"""Student profile and public catalog endpoints."""
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.applications.serializers import row
from app.audit.service import record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_student_profile, require_student
from app.models import Institution, LoanProduct, LoanRequirement, User
from app.models.enums import DOCUMENT_TYPE_LABELS, DocumentType

router = APIRouter(tags=["students"])

PROFILE_FIELDS = ["id", "date_of_birth", "gender", "nationality", "address_line", "city", "state", "postal_code", "pan_number", "aadhaar_last4", "passport_number"]


class ProfileIn(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=200)
    phone: str | None = Field(None, pattern=r"^\+?[0-9 \-]{7,20}$")
    date_of_birth: date | None = None
    gender: Literal["male", "female", "other", "undisclosed"] | None = None
    nationality: str | None = Field(None, max_length=64)
    address_line: str | None = Field(None, max_length=500)
    city: str | None = Field(None, max_length=100)
    state: str | None = Field(None, max_length=100)
    postal_code: str | None = Field(None, pattern=r"^[0-9A-Za-z \-]{3,12}$")
    pan_number: str | None = Field(None, pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$")
    aadhaar_last4: str | None = Field(None, pattern=r"^[0-9]{4}$")
    passport_number: str | None = Field(None, pattern=r"^[A-Z0-9]{6,20}$")

    @field_validator("pan_number", "passport_number", mode="before")
    @classmethod
    def upper(cls, v):
        return v.strip().upper() if isinstance(v, str) and v.strip() else None


def _profile(user: User, s) -> dict:
    return {**row(s, PROFILE_FIELDS), "full_name": user.full_name, "email": user.email, "phone": user.phone}


@router.get("/students/me")
def get_profile(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return _profile(user, get_student_profile(db, user))


@router.put("/students/me")
def update_profile(body: ProfileIn, request: Request, user: User = Depends(require_student), db: Session = Depends(get_db)):
    s = get_student_profile(db, user)
    data = body.model_dump(exclude_unset=True)
    for k in ("full_name", "phone"):
        if k in data and data[k] is not None:
            setattr(user, k, data.pop(k))
        else:
            data.pop(k, None)
    for k, v in data.items():
        setattr(s, k, v)
    record_audit(db, actor=user, action="student.profile_update", entity_type="student", entity_id=s.id, details={"fields": list(body.model_dump(exclude_unset=True))}, request=request)
    db.commit()
    return _profile(user, s)


# ------------------------------------------------------------------ catalog (any signed-in user)


@router.get("/catalog/loan-products")
def catalog_products(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [row(p, ["id", "code", "name", "description", "min_amount", "max_amount", "interest_rate", "max_tenure_months", "moratorium_months", "collateral_threshold", "study_location"])
            for p in db.scalars(select(LoanProduct).where(LoanProduct.is_active.is_(True)).order_by(LoanProduct.name))]


@router.get("/catalog/institutions")
def catalog_institutions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    insts = db.scalars(select(Institution).options(selectinload(Institution.courses)).order_by(Institution.name)).all()
    return [{**row(i, ["id", "name", "university", "city", "country", "category", "is_recognized"]),
             "courses": [row(c, ["id", "name", "level", "duration_months", "is_professional"]) for c in sorted(i.courses, key=lambda c: c.name)]} for i in insts]


@router.get("/catalog/document-types")
def catalog_document_types(user: User = Depends(get_current_user)):
    return [{"value": t.value, "label": DOCUMENT_TYPE_LABELS[t.value]} for t in DocumentType if t != DocumentType.UNKNOWN]


@router.get("/catalog/upload-limit")
def catalog_upload_limit(user: User = Depends(get_current_user)):
    return {"max_mb": get_settings().max_upload_mb}


@router.get("/catalog/requirements")
def catalog_requirements(loan_product_id: uuid.UUID | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(LoanRequirement).where(
        LoanRequirement.is_active.is_(True), (LoanRequirement.loan_product_id.is_(None)) | (LoanRequirement.loan_product_id == loan_product_id)
    ).order_by(LoanRequirement.sort_order)).all()
    return [row(r, ["id", "code", "name", "description", "accepted_types", "level", "condition", "min_count"]) for r in rows]
