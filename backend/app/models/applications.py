import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, enum_check, uuid_pk
from app.models.enums import ApplicationStatus, QCStatus


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        CheckConstraint(enum_check("status", [s.value for s in ApplicationStatus]), name="ck_application_status"),
        CheckConstraint(enum_check("qc_status", [s.value for s in QCStatus]), name="ck_application_qc_status"),
        CheckConstraint("requested_amount IS NULL OR requested_amount > 0", name="ck_application_amount"),
        Index("ix_applications_status_created", "status", "created_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    reference_no: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)
    loan_product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("loan_products.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(32), default=ApplicationStatus.DRAFT.value, nullable=False, index=True)
    qc_status: Mapped[str] = mapped_column(String(16), default=QCStatus.PENDING.value, nullable=False, index=True)
    current_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Requested loan
    requested_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    tenure_months: Mapped[int | None] = mapped_column(Integer)
    loan_purpose: Mapped[str | None] = mapped_column(Text)

    # Personal snapshot as declared on the form (compared against documents)
    applicant_name: Mapped[str | None] = mapped_column(String(200))
    applicant_dob: Mapped[date | None] = mapped_column(Date)
    applicant_gender: Mapped[str | None] = mapped_column(String(16))
    applicant_phone: Mapped[str | None] = mapped_column(String(20))
    applicant_address: Mapped[str | None] = mapped_column(Text)
    applicant_city: Mapped[str | None] = mapped_column(String(100))
    applicant_state: Mapped[str | None] = mapped_column(String(100))
    applicant_postal_code: Mapped[str | None] = mapped_column(String(12))
    applicant_pan: Mapped[str | None] = mapped_column(String(10))
    applicant_aadhaar_last4: Mapped[str | None] = mapped_column(String(4))
    applicant_passport: Mapped[str | None] = mapped_column(String(20))

    # College & course as declared
    institution_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("institutions.id", ondelete="SET NULL"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id", ondelete="SET NULL"))
    institution_name: Mapped[str | None] = mapped_column(String(255))
    university_name: Mapped[str | None] = mapped_column(String(255))
    course_name: Mapped[str | None] = mapped_column(String(255))
    course_level: Mapped[str | None] = mapped_column(String(32))
    course_duration_months: Mapped[int | None] = mapped_column(Integer)
    course_start_date: Mapped[date | None] = mapped_column(Date)
    study_country: Mapped[str | None] = mapped_column(String(64))
    admission_status: Mapped[str | None] = mapped_column(String(32))  # confirmed | provisional | applied

    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submission_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    student: Mapped["Student"] = relationship(back_populates="applications")
    loan_product: Mapped["LoanProduct | None"] = relationship()
    institution: Mapped["Institution | None"] = relationship()
    course: Mapped["Course | None"] = relationship()
    co_applicants: Mapped[list["CoApplicant"]] = relationship(back_populates="application", cascade="all, delete-orphan", order_by="CoApplicant.created_at")
    academic_records: Mapped[list["AcademicRecord"]] = relationship(back_populates="application", cascade="all, delete-orphan", order_by="AcademicRecord.created_at")
    financial_details: Mapped["FinancialDetails | None"] = relationship(back_populates="application", uselist=False, cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(back_populates="application", cascade="all, delete-orphan", order_by="Document.created_at")


class CoApplicant(TimestampMixin, Base):
    __tablename__ = "co_applicants"
    __table_args__ = (CheckConstraint("annual_income IS NULL OR annual_income >= 0", name="ck_coapp_income"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    relationship_to_student: Mapped[str] = mapped_column(String(32), nullable=False)  # father | mother | guardian | spouse | sibling
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    occupation_type: Mapped[str | None] = mapped_column(String(32))  # salaried | self_employed | retired | other
    employer_name: Mapped[str | None] = mapped_column(String(200))
    annual_income: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    existing_monthly_emi: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    pan_number: Mapped[str | None] = mapped_column(String(10))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    application: Mapped[Application] = relationship(back_populates="co_applicants")


class AcademicRecord(TimestampMixin, Base):
    __tablename__ = "academic_records"
    __table_args__ = (
        CheckConstraint("marks_obtained IS NULL OR marks_obtained >= 0", name="ck_academic_marks"),
        CheckConstraint("max_marks IS NULL OR max_marks > 0", name="ck_academic_max"),
        CheckConstraint("percentage IS NULL OR (percentage >= 0 AND percentage <= 100)", name="ck_academic_pct"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    level: Mapped[str] = mapped_column(String(32), nullable=False)  # secondary | higher_secondary | undergraduate | postgraduate | entrance
    examination: Mapped[str | None] = mapped_column(String(200))
    institution: Mapped[str | None] = mapped_column(String(255))
    board_or_university: Mapped[str | None] = mapped_column(String(255))
    marks_obtained: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    max_marks: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    passing_year: Mapped[int | None] = mapped_column(Integer)

    application: Mapped[Application] = relationship(back_populates="academic_records")


class FinancialDetails(TimestampMixin, Base):
    __tablename__ = "financial_details"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False)
    tuition_fee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    living_expenses: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    other_expenses: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total_course_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    own_contribution: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    scholarship_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    family_annual_income: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    existing_liabilities: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    existing_monthly_emi: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    collateral_offered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    collateral_type: Mapped[str | None] = mapped_column(String(64))
    collateral_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    credit_check_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    credit_score: Mapped[int | None] = mapped_column(Integer)  # only populated by an authorised bureau adapter / manager entry

    application: Mapped[Application] = relationship(back_populates="financial_details")


from app.models.catalog import Course, Institution, LoanProduct  # noqa: E402,F401
from app.models.documents import Document  # noqa: E402,F401
from app.models.users import Student  # noqa: E402,F401
