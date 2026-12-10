"""Configuration entities: institutions, courses, loan products, document requirements, rules."""
import uuid
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, enum_check, uuid_pk
from app.models.enums import DocumentType, RequirementLevel, Severity


class Institution(TimestampMixin, Base):
    __tablename__ = "institutions"
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    university: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(64), default="India", nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="standard", nullable=False)  # premier | standard | unlisted
    is_recognized: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    courses: Mapped[list["Course"]] = relationship(back_populates="institution", cascade="all, delete-orphan")


class Course(TimestampMixin, Base):
    __tablename__ = "courses"
    __table_args__ = (UniqueConstraint("institution_id", "name", name="uq_course_institution_name"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    institution_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("institutions.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    level: Mapped[str] = mapped_column(String(32), nullable=False)  # undergraduate | postgraduate | doctoral | diploma
    duration_months: Mapped[int] = mapped_column(Integer, nullable=False)
    is_professional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    institution: Mapped[Institution] = relationship(back_populates="courses")


class LoanProduct(TimestampMixin, Base):
    __tablename__ = "loan_products"
    __table_args__ = (
        CheckConstraint("min_amount >= 0 AND max_amount >= min_amount", name="ck_loan_product_amounts"),
        CheckConstraint("interest_rate >= 0", name="ck_loan_product_rate"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    min_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    max_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    interest_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    max_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    moratorium_months: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    collateral_threshold: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    study_location: Mapped[str] = mapped_column(String(16), default="domestic", nullable=False)  # domestic | abroad | any
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LoanRequirement(TimestampMixin, Base):
    """Configurable document checklist item.

    `loan_product_id` NULL means the requirement applies to every product.
    `condition` (for conditional requirements) is a small JSON expression evaluated
    against the application context, e.g. {"field": "co_applicant.occupation", "op": "eq", "value": "salaried"}.
    `accepted_types` lets one requirement be satisfied by several document types (e.g. identity proof).
    """

    __tablename__ = "loan_requirements"
    __table_args__ = (CheckConstraint(enum_check("level", [l.value for l in RequirementLevel]), name="ck_requirement_level"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    loan_product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("loan_products.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    accepted_types: Mapped[list] = mapped_column(JSONB, nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    condition: Mapped[dict | None] = mapped_column(JSONB)
    required_fields: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    min_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_age_days: Mapped[int | None] = mapped_column(Integer)  # expiry/recency check
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=100, nullable=False)

    loan_product: Mapped[LoanProduct | None] = relationship()


class ValidationRule(TimestampMixin, Base):
    """Configurable rule. `scope` = 'eligibility' (bank-specific lending criteria) or 'qc' (QC tolerance settings).

    `config` shape for eligibility rules:
      {"metric": "requested_to_cost_ratio", "operator": "lte", "value": 0.9}
    Metrics are computed by the eligibility engine (see app/eligibility/metrics.py).
    """

    __tablename__ = "validation_rules"
    __table_args__ = (
        CheckConstraint("scope IN ('eligibility','qc')", name="ck_rule_scope"),
        CheckConstraint(enum_check("severity", [s.value for s in Severity]), name="ck_rule_severity"),
        UniqueConstraint("code", name="uq_rule_code"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    loan_product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("loan_products.id", ondelete="CASCADE"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


ALL_DOCUMENT_TYPES = [t.value for t in DocumentType]
