"""Seed reference data: roles, loan products, institutions, document checklist, eligibility rules,
and staff accounts.

    python -m app.seed

Staff passwords are read from the environment (SEED_ADMIN_PASSWORD, SEED_MANAGER_PASSWORD).
If not set, strong random passwords are generated and printed once. Nothing is hard-coded.
All institutions and people are fictional sample data.
"""
from __future__ import annotations

import os
import secrets
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import Course, Institution, LoanManager, LoanProduct, LoanRequirement, Role, User, ValidationRule
from app.models.enums import RoleName

ROLES = {RoleName.STUDENT: "Education loan applicant", RoleName.LOAN_MANAGER: "Bank loan officer", RoleName.ADMIN: "Platform administrator"}

PRODUCTS = [
    dict(code="EDU-DOM", name="Domestic Education Loan", description="For full-time courses at recognised Indian institutions.", min_amount=Decimal("50000"),
         max_amount=Decimal("2500000"), interest_rate=Decimal("9.50"), max_tenure_months=180, moratorium_months=12, collateral_threshold=Decimal("750000"), study_location="domestic"),
    dict(code="EDU-ABR", name="Study Abroad Loan", description="For postgraduate and undergraduate study at recognised universities abroad.", min_amount=Decimal("500000"),
         max_amount=Decimal("15000000"), interest_rate=Decimal("10.25"), max_tenure_months=180, moratorium_months=12, collateral_threshold=Decimal("4000000"), study_location="abroad"),
    dict(code="EDU-SKL", name="Skill Development Loan", description="Short vocational and certificate programmes.", min_amount=Decimal("25000"),
         max_amount=Decimal("150000"), interest_rate=Decimal("11.00"), max_tenure_months=84, moratorium_months=3, collateral_threshold=None, study_location="domestic"),
]

INSTITUTIONS = [
    ("Northfield Institute of Technology", "State Technical University", "Pune", "India", "premier", [
        ("B.Tech Computer Science and Engineering", "undergraduate", 48, True), ("B.Tech Electronics and Communication Engineering", "undergraduate", 48, True),
        ("M.Tech Data Science", "postgraduate", 24, True)]),
    ("Riverside College of Commerce", "Central Metropolitan University", "Bengaluru", "India", "standard", [
        ("Bachelor of Commerce", "undergraduate", 36, False), ("Master of Business Administration", "postgraduate", 24, True)]),
    ("Lakeshore Medical College", "Health Sciences University", "Hyderabad", "India", "premier", [
        ("Bachelor of Medicine and Bachelor of Surgery", "undergraduate", 66, True)]),
    ("Hillcrest University", "Hillcrest University", "Toronto", "Canada", "standard", [
        ("Master of Science in Computer Science", "postgraduate", 24, True)]),
]

REQUIREMENTS = [
    dict(code="identity_proof", name="Identity proof", description="PAN card, Aadhaar, passport, voter ID or driving licence of the student.",
         accepted_types=["pan_card", "aadhaar", "passport", "identity_proof"], level="mandatory", required_fields=["name", "date_of_birth"], sort_order=10),
    dict(code="pan_card", name="PAN card", description="Student PAN card.", accepted_types=["pan_card"], level="mandatory", required_fields=["document_number"], sort_order=20),
    dict(code="academic_record", name="Academic marksheet or transcript", description="Marksheet of the last qualifying examination.",
         accepted_types=["marksheet", "transcript"], level="mandatory", required_fields=["student_name", "percentage"], sort_order=30),
    dict(code="admission_letter", name="Admission letter", description="Offer/admission letter from the institution.", accepted_types=["admission_letter"],
         level="mandatory", required_fields=["student_name", "college", "course"], sort_order=40),
    dict(code="fee_structure", name="Fee structure", description="Official fee schedule for the full course.", accepted_types=["fee_structure"],
         level="mandatory", required_fields=["total_expenses"], sort_order=50),
    dict(code="income_certificate", name="Co-applicant income certificate", description="Income certificate of the parent/co-applicant, issued within the last 12 months.",
         accepted_types=["income_certificate"], level="mandatory", required_fields=["annual_income"], max_age_days=365, sort_order=60),
    dict(code="salary_slips", name="Co-applicant salary slips (last 3 months)", description="Required when the co-applicant is salaried.",
         accepted_types=["salary_slip"], level="conditional", condition={"field": "co_applicant.occupation_type", "op": "eq", "value": "salaried"}, min_count=3, sort_order=70),
    dict(code="passport_abroad", name="Passport (study abroad)", description="Required when the course is outside India.", accepted_types=["passport"], level="conditional",
         condition={"field": "studying_abroad", "op": "truthy"}, required_fields=["document_number", "expiry_date"], sort_order=80),
    dict(code="bank_statement", name="Bank statement (6 months)", description="Optional: co-applicant bank statement.", accepted_types=["bank_statement"], level="optional", sort_order=90),
    dict(code="supporting_certificates", name="Supporting certificates", description="Optional: scholarship, merit or other certificates.", accepted_types=["supporting_certificate"], level="optional", sort_order=100),
]

RULES = [
    dict(code="min_academic_percentage", name="Minimum academic score", category="academic", severity="high", config={"metric": "academic_percentage", "operator": "gte", "value": 60},
         description="Last qualifying examination score of at least 60%."),
    dict(code="recognised_institution", name="Recognised institution", category="institution", severity="high", config={"metric": "institution_recognized", "operator": "is_true"},
         description="The institution must be in the bank's recognised list."),
    dict(code="admission_confirmed", name="Confirmed admission", category="institution", severity="medium", config={"metric": "admission_confirmed", "operator": "is_true"},
         description="Admission must be confirmed (not provisional)."),
    dict(code="course_duration_limit", name="Course duration limit", category="course", severity="low", config={"metric": "course_duration_months", "operator": "lte", "value": 72},
         description="Course duration up to 6 years."),
    dict(code="amount_within_cost", name="Loan within course cost", category="expenses", severity="high", config={"metric": "requested_to_cost_ratio", "operator": "lte", "value": 1.0},
         description="Requested amount must not exceed the documented course cost net of scholarships."),
    dict(code="amount_within_product", name="Amount within product limits", category="expenses", severity="high", config={"metric": "loan_within_product_limits", "operator": "is_true"},
         description="Requested amount must be within the loan product's minimum and maximum."),
    dict(code="min_co_applicant_income", name="Minimum co-applicant income", category="repayment", severity="high", config={"metric": "co_applicant_income", "operator": "gte", "value": 300000},
         description="Co-applicant annual income of at least 3,00,000."),
    dict(code="max_foir", name="Repayment capacity (FOIR)", category="repayment", severity="high", config={"metric": "foir", "operator": "lte", "value": 0.5},
         description="Existing EMIs plus the estimated new EMI must not exceed 50% of monthly income."),
    dict(code="credit_score_check", name="Credit score", category="credit", severity="high",
         config={"metric": "credit_score", "operator": "gte", "value": 650, "when": {"field": "credit_score", "op": "truthy"}},
         description="Applies only when the applicant consented and an authorised credit report was recorded."),
    dict(code="collateral_coverage", name="Collateral coverage", category="collateral", severity="high",
         config={"metric": "collateral_coverage", "operator": "gte", "value": 1.0, "when": {"field": "collateral_required", "op": "truthy"}},
         description="Collateral worth at least the loan amount when the amount exceeds the product's collateral threshold."),
    dict(code="applicant_age_range", name="Applicant age", category="applicant", severity="medium", config={"metric": "applicant_age", "operator": "between", "value": [16, 35]},
         description="Applicant aged 16 to 35."),
]

QC_TOLERANCES = dict(code="qc_tolerances", name="Cross-validation tolerances", scope="qc", category="cross_validation", severity="medium",
                     config={"name_pass": 0.97, "name_warn": 0.80, "org_pass": 0.85, "course_pass": 0.80, "percentage_abs": 0.5, "income_pct_warn": 0.10, "income_pct_fail": 0.25, "fee_pct": 0.05},
                     description="Similarity thresholds and numeric tolerances used by the QC cross-document validation stage.")


def _password(env: str, generated: dict) -> str:
    v = os.environ.get(env) or generated.get(env)
    if v:
        return v
    v = secrets.token_urlsafe(12) + "9a"
    generated[env] = v
    return v


def seed(db: Session, *, with_staff: bool = True) -> dict:
    generated: dict[str, str] = {}
    roles = {}
    for name, desc in ROLES.items():
        r = db.scalar(select(Role).where(Role.name == name.value))
        if r is None:
            r = Role(name=name.value, description=desc)
            db.add(r)
            db.flush()
        roles[name] = r

    if not db.scalar(select(LoanProduct.id).limit(1)):
        for p in PRODUCTS:
            db.add(LoanProduct(**p))
    if not db.scalar(select(Institution.id).limit(1)):
        for name, uni, city, country, cat, courses in INSTITUTIONS:
            inst = Institution(name=name, university=uni, city=city, country=country, category=cat, is_recognized=True)
            db.add(inst)
            db.flush()
            for cname, level, months, prof in courses:
                db.add(Course(institution_id=inst.id, name=cname, level=level, duration_months=months, is_professional=prof))
    if not db.scalar(select(LoanRequirement.id).limit(1)):
        for r in REQUIREMENTS:
            db.add(LoanRequirement(**r))
    if not db.scalar(select(ValidationRule.id).where(ValidationRule.scope == "eligibility").limit(1)):
        for r in RULES:
            db.add(ValidationRule(scope="eligibility", **r))
    if not db.scalar(select(ValidationRule.id).where(ValidationRule.code == "qc_tolerances")):
        db.add(ValidationRule(**QC_TOLERANCES))

    if with_staff:
        staff = [
            ("admin@edvance-demo.in", "Platform Administrator", RoleName.ADMIN, "SEED_ADMIN_PASSWORD", None),
            ("manager@edvance-demo.in", "Priya Nair (Senior Loan Officer)", RoleName.LOAN_MANAGER, "SEED_MANAGER_PASSWORD", ("LM-1001", "Pune Main Branch", True)),
            ("officer@edvance-demo.in", "Karan Mehta (Loan Officer)", RoleName.LOAN_MANAGER, "SEED_MANAGER_PASSWORD", ("LM-1002", "Pune Main Branch", False)),
        ]
        for email, name, role, env, mgr in staff:
            if db.scalar(select(User.id).where(User.email == email)):
                continue
            u = User(email=email, full_name=name, password_hash=hash_password(_password(env, generated)), role_id=roles[role].id)
            db.add(u)
            db.flush()
            if mgr:
                db.add(LoanManager(user_id=u.id, employee_code=mgr[0], branch=mgr[1], can_record_decisions=mgr[2]))
    db.commit()
    return generated


if __name__ == "__main__":
    with SessionLocal() as session:
        gen = seed(session)
    print("Seed complete.")
    if gen:
        print("Generated staff passwords (store them now; they are not shown again):")
        for k, v in gen.items():
            print(f"  {k}={v}")
