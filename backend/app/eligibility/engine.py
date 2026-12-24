"""Rules-based eligibility assessment engine.

Bank-specific criteria live in `validation_rules` (scope='eligibility') and are fully
configurable by administrators. The engine computes a set of named metrics for an application,
evaluates every active rule, and explains each outcome as passed / failed / unresolved /
not_applicable. Verified document values (from QC extraction and manager corrections) take
precedence over self-declared form values, and every metric records its source.

The assessment is advisory. It never sanctions or rejects a loan: only authorised bank personnel
can record a lending decision.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from ai_engine.completeness.checker import evaluate_condition
from ai_engine.normalize import normalize_org
from app.models import Application, LoanProduct

METRIC_CATALOG: dict[str, dict[str, str]] = {
    "academic_percentage": {"label": "Latest qualifying exam percentage", "unit": "%"},
    "institution_recognized": {"label": "Institution is recognised", "unit": "bool"},
    "institution_category": {"label": "Institution category (premier/standard/unlisted)", "unit": "text"},
    "course_level": {"label": "Course level", "unit": "text"},
    "course_duration_months": {"label": "Course duration", "unit": "months"},
    "admission_confirmed": {"label": "Admission confirmed", "unit": "bool"},
    "total_course_cost": {"label": "Total course cost", "unit": "INR"},
    "requested_amount": {"label": "Requested loan amount", "unit": "INR"},
    "requested_to_cost_ratio": {"label": "Requested amount / net course cost", "unit": "ratio"},
    "margin_money_ratio": {"label": "Own contribution + scholarship / total cost", "unit": "ratio"},
    "co_applicant_income": {"label": "Co-applicant annual income", "unit": "INR"},
    "existing_monthly_emi": {"label": "Existing monthly EMI obligations", "unit": "INR"},
    "existing_liabilities": {"label": "Existing liabilities", "unit": "INR"},
    "estimated_emi": {"label": "Estimated EMI on requested loan", "unit": "INR"},
    "foir": {"label": "Fixed obligations to income ratio (incl. new EMI)", "unit": "ratio"},
    "credit_score": {"label": "Credit score (only with consent and authorised bureau data)", "unit": "score"},
    "collateral_required": {"label": "Collateral required for requested amount", "unit": "bool"},
    "collateral_coverage": {"label": "Collateral value / requested amount", "unit": "ratio"},
    "applicant_age": {"label": "Applicant age", "unit": "years"},
    "loan_within_product_limits": {"label": "Requested amount within product limits", "unit": "bool"},
}

OPERATORS = {"gte", "gt", "lte", "lt", "eq", "ne", "in", "not_in", "between", "is_true", "is_false"}


@dataclass
class Metric:
    value: Any
    source: str


def _f(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _passing_year(doc) -> str:
    return next((f.normalized_value or f.value or "" for f in doc.current_version.extracted_fields if f.field_name == "passing_year"), "")


def _verified(app: Application, doc_types: set[str], field: str) -> tuple[float | None, str | None]:
    """Value from the best processed document of the given types (human-verified first)."""
    best = None
    docs = [d for d in app.documents if d.status != "DELETED" and d.effective_type in doc_types and d.current_version]
    # With several marksheets, the latest one is the qualifying exam
    for doc in sorted(docs, key=_passing_year, reverse=True):
        for f in doc.current_version.extracted_fields:
            if f.field_name == field and f.status in ("extracted", "confirmed", "corrected"):
                rank = 2 if f.status in ("confirmed", "corrected") else 1
                val = _f(f.normalized_value or f.value)
                if val is not None and (best is None or rank > best[0]):
                    best = (rank, val, f"{'verified' if rank == 2 else 'extracted'} from {doc.effective_type.replace('_', ' ')}")
    return (best[1], best[2]) if best else (None, None)


def emi(principal: float, annual_rate: float, months: int) -> float:
    r = annual_rate / 12 / 100
    if r == 0:
        return principal / months
    return principal * r * (1 + r) ** months / ((1 + r) ** months - 1)


def compute_metrics(app: Application, product: LoanProduct | None) -> dict[str, Metric]:
    m: dict[str, Metric] = {}
    fin = app.financial_details
    co = app.co_applicants[0] if app.co_applicants else None

    # academics: prefer most recent record; verified marksheet value if available
    recs = sorted([r for r in app.academic_records if r.level != "entrance"], key=lambda r: (r.passing_year or 0), reverse=True)
    v, src = _verified(app, {"marksheet", "transcript"}, "percentage")
    if v is not None:
        m["academic_percentage"] = Metric(v, src)
    elif recs and recs[0].percentage is not None:
        m["academic_percentage"] = Metric(float(recs[0].percentage), "declared on application form")
    else:
        m["academic_percentage"] = Metric(None, "not available")

    inst = app.institution if app.institution and normalize_org(app.institution.name) == normalize_org(app.institution_name) else None
    m["institution_recognized"] = Metric(inst.is_recognized if inst else None, "institution master" if inst else "institution not in master list")
    m["institution_category"] = Metric(inst.category if inst else "unlisted", "institution master" if inst else "institution not in master list")
    m["course_level"] = Metric(app.course_level, "application form")
    dur, src = _verified(app, {"admission_letter"}, "course_duration_months")
    m["course_duration_months"] = Metric(dur if dur is not None else app.course_duration_months, src or "application form")

    adm_status = None
    for doc in app.documents:
        if doc.effective_type == "admission_letter" and doc.current_version:
            for f in doc.current_version.extracted_fields:
                if f.field_name == "admission_status" and f.value:
                    adm_status = f.normalized_value or f.value
    m["admission_confirmed"] = Metric(None if adm_status is None and app.admission_status is None else (adm_status or app.admission_status) == "confirmed",
                                      "admission letter" if adm_status else "application form")

    total, src = _verified(app, {"fee_structure"}, "total_expenses")
    if total is None and fin and fin.total_course_cost is not None:
        total, src = float(fin.total_course_cost), "declared on application form"
    m["total_course_cost"] = Metric(total, src or "not available")
    req = _f(app.requested_amount)
    m["requested_amount"] = Metric(req, "application form")
    own = _f(fin.own_contribution) if fin else None
    sch = _f(fin.scholarship_amount) if fin else None
    if total and req:
        net = total - (sch or 0)
        m["requested_to_cost_ratio"] = Metric(round(req / net, 4) if net > 0 else None, "computed")
        m["margin_money_ratio"] = Metric(round(((own or 0) + (sch or 0)) / total, 4), "computed")
    else:
        m["requested_to_cost_ratio"] = Metric(None, "missing cost or amount")
        m["margin_money_ratio"] = Metric(None, "missing cost or amount")

    inc, src = _verified(app, {"income_certificate"}, "annual_income")
    if inc is None and co and co.annual_income is not None:
        inc, src = float(co.annual_income), "declared on application form"
    if inc is None and fin and fin.family_annual_income is not None:
        inc, src = float(fin.family_annual_income), "declared family income"
    m["co_applicant_income"] = Metric(inc, src or "not available")
    existing_emi = (_f(co.existing_monthly_emi) if co else None) or 0
    existing_emi += (_f(fin.existing_monthly_emi) if fin else None) or 0
    m["existing_monthly_emi"] = Metric(existing_emi, "application form")
    m["existing_liabilities"] = Metric(_f(fin.existing_liabilities) if fin else None, "application form")

    rate = _f(product.interest_rate) if product else None
    tenure = app.tenure_months or (product.max_tenure_months if product else None)
    if req and rate is not None and tenure:
        new_emi = round(emi(req, rate, tenure), 2)
        m["estimated_emi"] = Metric(new_emi, f"computed at {rate}% over {tenure} months")
        m["foir"] = Metric(round((existing_emi + new_emi) / (inc / 12), 4) if inc else None, "computed" if inc else "income not available")
    else:
        m["estimated_emi"] = Metric(None, "loan product, amount or tenure missing")
        m["foir"] = Metric(None, "loan product, amount or tenure missing")

    if fin and fin.credit_check_consent and fin.credit_score is not None:
        m["credit_score"] = Metric(fin.credit_score, "recorded by authorised staff")
    else:
        m["credit_score"] = Metric(None, "no consent or no authorised bureau data (no bureau integration is configured)")

    threshold = _f(product.collateral_threshold) if product else None
    m["collateral_required"] = Metric(bool(req and threshold is not None and req > threshold), "loan product threshold")
    cv = _f(fin.collateral_value) if fin and fin.collateral_offered else None
    m["collateral_coverage"] = Metric(round(cv / req, 4) if cv and req else (0.0 if req else None), "application form")

    if app.applicant_dob:
        today = date.today()
        age = today.year - app.applicant_dob.year - ((today.month, today.day) < (app.applicant_dob.month, app.applicant_dob.day))
        m["applicant_age"] = Metric(age, "application form")
    else:
        m["applicant_age"] = Metric(None, "not available")
    if product and req:
        m["loan_within_product_limits"] = Metric(float(product.min_amount) <= req <= float(product.max_amount), f"product {product.code}")
    else:
        m["loan_within_product_limits"] = Metric(None, "loan product or amount missing")
    return m


def _compare(actual: Any, op: str, expected: Any) -> bool:
    if op == "is_true":
        return actual is True
    if op == "is_false":
        return actual is False
    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "in":
        return actual in (expected or [])
    if op == "not_in":
        return actual not in (expected or [])
    a = float(actual)
    if op == "between":
        lo, hi = expected
        return float(lo) <= a <= float(hi)
    e = float(expected)
    return {"gte": a >= e, "gt": a > e, "lte": a <= e, "lt": a < e}[op]


def evaluate_rules(rules: list[dict], metrics: dict[str, Metric]) -> list[dict]:
    ctx = {k: v.value for k, v in metrics.items()}
    results = []
    for r in rules:
        cfg = r["config"]
        metric = cfg.get("metric")
        op = cfg.get("operator")
        expected = cfg.get("value")
        base = {"rule_id": r["id"], "code": r["code"], "name": r["name"], "category": r["category"], "severity": r["severity"], "metric": metric,
                "operator": op, "expected": expected, "description": r.get("description")}
        if cfg.get("when") and not evaluate_condition(cfg["when"], ctx):
            results.append({**base, "outcome": "not_applicable", "actual": ctx.get(metric), "source": None, "explanation": "Rule condition does not apply to this application."})
            continue
        if metric not in metrics or op not in OPERATORS:
            results.append({**base, "outcome": "unresolved", "actual": None, "source": None, "explanation": "Rule is misconfigured (unknown metric or operator)."})
            continue
        mv = metrics[metric]
        if mv.value is None:
            results.append({**base, "outcome": "unresolved", "actual": None, "source": mv.source,
                            "explanation": f"{METRIC_CATALOG[metric]['label']} is not available ({mv.source}). Manual assessment required."})
            continue
        try:
            ok = _compare(mv.value, op, expected)
        except (TypeError, ValueError):
            results.append({**base, "outcome": "unresolved", "actual": mv.value, "source": mv.source, "explanation": "Value could not be compared."})
            continue
        label = METRIC_CATALOG[metric]["label"]
        results.append({**base, "outcome": "passed" if ok else "failed", "actual": mv.value, "source": mv.source,
                        "explanation": f"{label} is {mv.value} ({mv.source}); rule requires {op} {expected}."})
    return results


def summarise(results: list[dict]) -> tuple[str, int, int, int]:
    passed = sum(1 for r in results if r["outcome"] == "passed")
    failed = sum(1 for r in results if r["outcome"] == "failed")
    unresolved = sum(1 for r in results if r["outcome"] == "unresolved")
    outcome = "DOES_NOT_MEET" if failed else "UNRESOLVED" if unresolved else "MEETS_CRITERIA"
    return outcome, passed, failed, unresolved


def recommended_amount(app: Application, product: LoanProduct | None, metrics: dict[str, Metric]) -> Decimal | None:
    req = metrics["requested_amount"].value
    total = metrics["total_course_cost"].value
    if req is None:
        return None
    cap = req
    if total:
        fin = app.financial_details
        cap = min(cap, total - float((fin.scholarship_amount or 0) if fin else 0) - float((fin.own_contribution or 0) if fin else 0))
    if product:
        cap = min(cap, float(product.max_amount))
    return Decimal(str(round(max(cap, 0), 2)))
