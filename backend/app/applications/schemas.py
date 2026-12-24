import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

PAN_RE = r"^[A-Z]{5}[0-9]{4}[A-Z]$"
# Rupees and paise. The ceiling keeps every total inside its database column.
Money = Annotated[Decimal, Field(le=1_000_000_000, decimal_places=2)]
Marks = Annotated[Decimal, Field(le=100_000, decimal_places=2)]


class PersonalIn(BaseModel):
    applicant_name: str | None = Field(None, min_length=2, max_length=200)
    applicant_dob: date | None = None
    applicant_gender: Literal["male", "female", "other", "undisclosed"] | None = None
    applicant_phone: str | None = Field(None, pattern=r"^\+?[0-9 \-]{7,20}$")
    applicant_address: str | None = Field(None, max_length=500)
    applicant_city: str | None = Field(None, max_length=100)
    applicant_state: str | None = Field(None, max_length=100)
    applicant_postal_code: str | None = Field(None, pattern=r"^[0-9A-Za-z \-]{3,12}$")
    applicant_pan: str | None = Field(None, pattern=PAN_RE)
    applicant_aadhaar_last4: str | None = Field(None, pattern=r"^[0-9]{4}$")
    applicant_passport: str | None = Field(None, pattern=r"^[A-Z0-9]{6,20}$")

    @field_validator("applicant_pan", "applicant_passport", mode="before")
    @classmethod
    def upper(cls, v):
        return v.strip().upper() if isinstance(v, str) and v.strip() else None

    @field_validator("applicant_dob")
    @classmethod
    def dob_reasonable(cls, v):
        if v and not (date(1950, 1, 1) <= v <= date.today()):
            raise ValueError("Date of birth is not valid")
        return v


class CourseIn(BaseModel):
    institution_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    institution_name: str | None = Field(None, max_length=255)
    university_name: str | None = Field(None, max_length=255)
    course_name: str | None = Field(None, max_length=255)
    course_level: Literal["undergraduate", "postgraduate", "doctoral", "diploma"] | None = None
    course_duration_months: int | None = Field(None, ge=1, le=120)
    course_start_date: date | None = None
    study_country: str | None = Field(None, max_length=64)
    admission_status: Literal["confirmed", "provisional", "applied"] | None = None


class LoanIn(BaseModel):
    loan_product_id: uuid.UUID | None = None
    requested_amount: Money | None = Field(None, gt=0, le=100_000_000)
    tenure_months: int | None = Field(None, ge=6, le=240)
    loan_purpose: str | None = Field(None, max_length=1000)


class FinancialIn(BaseModel):
    tuition_fee: Money | None = Field(None, ge=0)
    living_expenses: Money | None = Field(None, ge=0)
    other_expenses: Money | None = Field(None, ge=0)
    own_contribution: Money | None = Field(None, ge=0)
    scholarship_amount: Money | None = Field(None, ge=0)
    family_annual_income: Money | None = Field(None, ge=0)
    existing_liabilities: Money | None = Field(None, ge=0)
    existing_monthly_emi: Money | None = Field(None, ge=0)
    collateral_offered: bool = False
    collateral_type: str | None = Field(None, max_length=64)
    collateral_value: Money | None = Field(None, ge=0)
    credit_check_consent: bool = False


class AcademicRecordIn(BaseModel):
    level: Literal["secondary", "higher_secondary", "undergraduate", "postgraduate", "entrance"]
    examination: str | None = Field(None, max_length=200)
    institution: str | None = Field(None, max_length=255)
    board_or_university: str | None = Field(None, max_length=255)
    marks_obtained: Marks | None = Field(None, ge=0)
    max_marks: Marks | None = Field(None, gt=0)
    percentage: Decimal | None = Field(None, ge=0, le=100, decimal_places=2)
    passing_year: int | None = Field(None, ge=1980, le=2100)

    @model_validator(mode="after")
    def check_marks(self):
        if self.marks_obtained is not None and self.max_marks is not None:
            if self.marks_obtained > self.max_marks:
                raise ValueError("Marks obtained cannot exceed maximum marks")
            if self.percentage is None:
                self.percentage = (self.marks_obtained / self.max_marks * 100).quantize(Decimal("0.01"))
        return self


class CoApplicantIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    relationship_to_student: Literal["father", "mother", "guardian", "spouse", "sibling", "other"]
    date_of_birth: date | None = None
    occupation_type: Literal["salaried", "self_employed", "retired", "other"] | None = None
    employer_name: str | None = Field(None, max_length=200)
    annual_income: Money | None = Field(None, ge=0)
    existing_monthly_emi: Money | None = Field(None, ge=0)
    phone: str | None = Field(None, pattern=r"^\+?[0-9 \-]{7,20}$")
    email: EmailStr | None = None
    pan_number: str | None = Field(None, pattern=PAN_RE)
    is_primary: bool = True

    @field_validator("pan_number", mode="before")
    @classmethod
    def upper(cls, v):
        return v.strip().upper() if isinstance(v, str) and v.strip() else None


class ApplicationUpdate(BaseModel):
    """Partial update; each section is optional so the multi-step form can save drafts step by step."""

    current_step: int | None = Field(None, ge=1, le=7)
    personal: PersonalIn | None = None
    course: CourseIn | None = None
    loan: LoanIn | None = None
    financial: FinancialIn | None = None
    academic_records: list[AcademicRecordIn] | None = Field(None, max_length=10)
    co_applicants: list[CoApplicantIn] | None = Field(None, max_length=3)


class ApplicationCreate(BaseModel):
    loan_product_id: uuid.UUID | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)
