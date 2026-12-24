"""Stage 5 - cross-document validation.

Compares the application form against extracted document data and documents against each other.
All comparisons are deterministic: values are normalised (names, dates, money, organisation and
course names) and compared with explicit tolerances. Conflicts are reported as discrepancies with
both values, their sources, a severity, an explanation and a suggested action. Nothing is
overwritten - the form and documents keep their original values.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ai_engine.classification.classifier import ACADEMIC_TYPES, ID_TYPES
from ai_engine.normalize import course_similarity, has_devanagari, name_similarity, normalize_id, org_similarity, parse_amount
from ai_engine.types import DocumentData, Finding


@dataclass
class Tolerances:
    name_pass: float = 0.97
    name_warn: float = 0.80
    org_pass: float = 0.85
    course_pass: float = 0.80
    percentage_abs: float = 0.5
    income_pct_warn: float = 0.10
    income_pct_fail: float = 0.25
    fee_pct: float = 0.05

    @classmethod
    def from_config(cls, cfg: dict | None) -> "Tolerances":
        t = cls()
        for k, v in (cfg or {}).items():
            if hasattr(t, k):
                setattr(t, k, float(v))
        return t


FORM = "Application form"


def _dec(v) -> Decimal | None:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return parse_amount(str(v))


def _ok(code: str, title: str, field: str, a, sa, b, sb, docs, sim=None) -> Finding:
    return Finding("cross_validation", code, title, "pass", "info", field, str(a), sa, str(b), sb, docs, similarity=sim)


def _discrepancy(code, title, field, a, sa, b, sb, docs, severity, explanation, action, sim=None, status="fail") -> Finding:
    return Finding(
        "cross_validation", code, title, status, severity, field, None if a is None else str(a), sa, None if b is None else str(b), sb, docs,
        explanation=explanation, suggested_action=action, similarity=sim, requires_manual_review=severity in ("medium", "high", "critical"),
    )


def compare_names(field: str, a: str, sa: str, b: str, sb: str, docs: list[str], t: Tolerances, who: str = "student") -> Finding:
    sim = name_similarity(a, b)
    if sim >= t.name_pass and has_devanagari(a) == has_devanagari(b):
        return _ok("name_match", f"{who.capitalize()} name consistent", field, a, sa, b, sb, docs, sim)
    if sim >= t.name_warn and has_devanagari(a) != has_devanagari(b):
        return _discrepancy(
            "name_other_script", f"{who.capitalize()} name is written in another script", field, a, sa, b, sb, docs, "medium",
            f"The {who} name on {sb} ('{b}') sounds like {sa} ('{a}'), but one is in Hindi and the other in English, so spelling could not be compared.",
            "Read both names and confirm they are the same person.", sim, status="warn",
        )
    if sim >= t.name_warn:
        return _discrepancy(
            "name_minor_variation", f"{who.capitalize()} name spelling differs", field, a, sa, b, sb, docs, "medium",
            f"The {who} name on {sb} ('{b}') is similar but not identical to {sa} ('{a}'), similarity {sim:.0%}. This may be a spelling variant or OCR error.",
            "Compare the original document; confirm if it is the same person, or request a name-affidavit/corrected document.", sim, status="warn",
        )
    return _discrepancy(
        "name_mismatch", f"{who.capitalize()} name mismatch", field, a, sa, b, sb, docs, "high",
        f"The {who} name on {sb} ('{b}') does not match {sa} ('{a}'), similarity {sim:.0%}.",
        "Verify identity documents manually. The document may belong to another person.", sim,
    )


def cross_validate(form: dict, documents: list[DocumentData], tolerances: Tolerances | None = None) -> list[Finding]:
    t = tolerances or Tolerances()
    out: list[Finding] = []
    docs = [d for d in documents if d.processing_ok]
    # Marksheets and admission letters are always the student's, whoever the uploader says they belong to
    student_docs = [d for d in docs if d.belongs_to == "student" or d.effective_type in ACADEMIC_TYPES | {"admission_letter"}]
    by_type: dict[str, list[DocumentData]] = {}
    for d in docs:
        by_type.setdefault(d.effective_type, []).append(d)

    # 1. Student name across documents
    form_name = form.get("applicant_name")
    for d in student_docs:
        field = "student_name" if d.effective_type in ACADEMIC_TYPES | {"admission_letter"} else "name" if d.effective_type in ID_TYPES else None
        if field and form_name and d.value(field):
            out.append(compare_names("student_name", form_name, FORM, d.fields[field].value or d.value(field), d.label, [d.document_id], t))

    # 2. Date of birth: form vs identity documents, and identity documents vs each other
    form_dob = form.get("applicant_dob")
    id_dobs = [(d, d.value("date_of_birth")) for d in student_docs if d.effective_type in ID_TYPES and d.value("date_of_birth")]
    for d, dob in id_dobs:
        if form_dob:
            if dob == form_dob:
                out.append(_ok("dob_match", "Date of birth consistent", "date_of_birth", form_dob, FORM, dob, d.label, [d.document_id]))
            else:
                out.append(_discrepancy(
                    "dob_mismatch", "Date of birth mismatch", "date_of_birth", form_dob, FORM, dob, d.label, [d.document_id], "high",
                    f"The date of birth on {d.label} ({dob}) differs from the application form ({form_dob}).",
                    "Check the identity document. Ask the applicant to correct the form or provide a corrected document.",
                ))
    for i in range(len(id_dobs)):
        for j in range(i + 1, len(id_dobs)):
            (d1, v1), (d2, v2) = id_dobs[i], id_dobs[j]
            if v1 != v2:
                out.append(_discrepancy(
                    "dob_document_conflict", "Identity documents disagree on date of birth", "date_of_birth", v1, d1.label, v2, d2.label,
                    [d1.document_id, d2.document_id], "high", f"{d1.label} shows {v1} but {d2.label} shows {v2}.",
                    "Verify both identity documents against originals.",
                ))

    # 3/4/5. College, course, duration vs admission letter & fee structure
    for d in by_type.get("admission_letter", []) + by_type.get("fee_structure", []):
        college_field = "college" if d.effective_type == "admission_letter" else "institution"
        if form.get("institution_name") and d.value(college_field):
            sim = org_similarity(form["institution_name"], d.value(college_field))
            if sim >= t.org_pass:
                out.append(_ok("institution_match", "Institution consistent", "institution", form["institution_name"], FORM, d.value(college_field), d.label, [d.document_id], sim))
            else:
                out.append(_discrepancy(
                    "institution_mismatch", "Institution mismatch", "institution", form["institution_name"], FORM, d.value(college_field), d.label, [d.document_id],
                    "high", f"The institution on {d.label} does not match the form (similarity {sim:.0%}).", "Confirm which institution the student is joining.", sim,
                ))
        if form.get("course_name") and d.value("course"):
            sim = course_similarity(form["course_name"], d.value("course"))
            if sim >= t.course_pass:
                out.append(_ok("course_match", "Course consistent", "course", form["course_name"], FORM, d.value("course"), d.label, [d.document_id], sim))
            else:
                out.append(_discrepancy(
                    "course_mismatch", "Course mismatch", "course", form["course_name"], FORM, d.value("course"), d.label, [d.document_id], "high",
                    f"The course on {d.label} ('{d.value('course')}') differs from the form ('{form['course_name']}'), similarity {sim:.0%}.",
                    "Confirm the course with the admission letter.", sim,
                ))
        if d.effective_type == "admission_letter":
            if form.get("course_duration_months") and d.value("course_duration_months"):
                a, b = int(form["course_duration_months"]), int(d.value("course_duration_months"))
                if a == b:
                    out.append(_ok("duration_match", "Course duration consistent", "course_duration_months", a, FORM, b, d.label, [d.document_id]))
                else:
                    out.append(_discrepancy(
                        "duration_mismatch", "Course duration mismatch", "course_duration_months", a, FORM, b, d.label, [d.document_id], "medium",
                        f"Form states {a} months; admission letter states {b} months.", "Confirm course duration; it affects loan tenure and moratorium.",
                    ))
            status = d.value("admission_status")
            if status == "provisional":
                out.append(_discrepancy(
                    "admission_provisional", "Admission is provisional", "admission_status", form.get("admission_status") or "-", FORM, status, d.label, [d.document_id], "medium",
                    "The admission letter indicates a provisional/conditional admission.", "Check the conditions of admission before eligibility assessment.", status="warn",
                ))

    # 6. Academic scores: declared vs marksheet
    marksheets = by_type.get("marksheet", []) + by_type.get("transcript", [])
    for rec in form.get("academic_records") or []:
        candidates = [m for m in marksheets if m.value("passing_year") and rec.get("passing_year") and str(rec["passing_year"]) == m.value("passing_year")]
        if not candidates and len(marksheets) == 1 and len(form.get("academic_records") or []) == 1:
            candidates = marksheets
        for m in candidates[:1]:
            declared_pct = _dec(rec.get("percentage"))
            doc_pct = _dec(m.value("percentage"))
            label = rec.get("examination") or rec.get("level")
            if declared_pct is not None and doc_pct is not None:
                diff = abs(float(declared_pct) - float(doc_pct))
                if diff <= t.percentage_abs:
                    out.append(_ok("academic_score_match", f"Declared score matches marksheet ({label})", "percentage", declared_pct, FORM, doc_pct, m.label, [m.document_id]))
                else:
                    out.append(_discrepancy(
                        "academic_score_mismatch", f"Declared score differs from marksheet ({label})", "percentage", declared_pct, FORM, doc_pct, m.label, [m.document_id],
                        "high" if diff > 5 else "medium",
                        f"Applicant declared {declared_pct}% but the marksheet shows {doc_pct}% (difference {diff:.2f} points).",
                        "Use the marksheet value after manual verification; ask the applicant to correct the form.",
                    ))
            dm, mm = _dec(rec.get("marks_obtained")), _dec(m.value("marks_obtained"))
            if dm is not None and mm is not None and abs(float(dm) - float(mm)) > 0.5:
                out.append(_discrepancy(
                    "academic_marks_mismatch", f"Declared marks differ from marksheet ({label})", "marks_obtained", dm, FORM, mm, m.label, [m.document_id], "medium",
                    f"Declared marks {dm} vs marksheet {mm}.", "Verify against the original marksheet.",
                ))

    # 7. Income: declared vs income certificate, and certificate holder vs co-applicant
    primary = (form.get("co_applicants") or [None])[0]
    declared_income = _dec(primary.get("annual_income")) if primary else None
    declared_source = "Co-applicant income (form)"
    if declared_income is None:
        declared_income, declared_source = _dec(form.get("family_annual_income")), "Family income (form)"
    for d in by_type.get("income_certificate", []):
        cert_income = _dec(d.value("annual_income"))
        if declared_income is not None and cert_income is not None and declared_income > 0:
            diff = abs(declared_income - cert_income) / declared_income
            if diff <= Decimal(str(t.income_pct_warn)):
                out.append(_ok("income_match", "Declared income matches certificate", "annual_income", declared_income, declared_source, cert_income, d.label, [d.document_id]))
            else:
                sev = "high" if diff > Decimal(str(t.income_pct_fail)) else "medium"
                out.append(_discrepancy(
                    "income_mismatch", "Declared income differs from income certificate", "annual_income", declared_income, declared_source, cert_income, d.label, [d.document_id], sev,
                    f"Declared annual income {declared_income:,.0f} vs certificate {cert_income:,.0f} ({float(diff):.0%} difference).",
                    "Verify income with the certificate, salary slips or bank statements; the certificate value should be used for assessment.",
                ))
        if primary and primary.get("full_name") and d.value("holder_name"):
            out.append(compare_names("income_holder", primary["full_name"], "Co-applicant name (form)", d.fields["holder_name"].value, d.label, [d.document_id], t, who="co-applicant"))
        elif primary and primary.get("full_name"):
            out.append(_discrepancy("income_holder_unread", "Income certificate holder not confirmed", "income_holder", primary["full_name"], "Co-applicant name (form)", None, d.label,
                                    [d.document_id], "medium", f"The holder's name could not be read from {d.label}.", "Check that the certificate is in the co-applicant's name.", status="warn"))

    # 8. Expenses: requested amount and declared tuition vs fee structure
    for d in by_type.get("fee_structure", []):
        total = _dec(d.value("total_expenses"))
        tuition = _dec(d.value("tuition_fee"))
        requested = _dec(form.get("requested_amount"))
        if requested is not None and total is not None:
            if requested <= total:
                out.append(_ok("requested_within_costs", "Requested amount within documented costs", "requested_amount", requested, FORM, total, d.label, [d.document_id]))
            else:
                out.append(_discrepancy(
                    "requested_exceeds_costs", "Requested amount exceeds documented costs", "requested_amount", requested, FORM, total, d.label, [d.document_id], "high",
                    f"Requested {requested:,.0f} exceeds the total estimated expenses of {total:,.0f} on the fee structure.",
                    "Reduce the loan amount or obtain documentation for additional expenses.",
                ))
        declared_tuition = _dec(form.get("tuition_fee"))
        if declared_tuition is not None and tuition is not None and tuition > 0:
            diff = abs(declared_tuition - tuition) / tuition
            if diff <= Decimal(str(t.fee_pct)):
                out.append(_ok("tuition_match", "Declared tuition matches fee structure", "tuition_fee", declared_tuition, FORM, tuition, d.label, [d.document_id]))
            else:
                out.append(_discrepancy(
                    "tuition_mismatch", "Declared tuition differs from fee structure", "tuition_fee", declared_tuition, FORM, tuition, d.label, [d.document_id], "medium",
                    f"Declared tuition {declared_tuition:,.0f} vs fee structure {tuition:,.0f}.", "Use the fee structure value after verification.",
                ))

    # 9. Identity numbers
    form_pan = normalize_id(form.get("applicant_pan"))
    for d in [x for x in student_docs if x.effective_type == "pan_card"]:
        doc_pan = d.value("document_number")
        if form_pan and doc_pan:
            if form_pan == doc_pan:
                out.append(_ok("pan_match", "PAN number consistent", "pan_number", form_pan, FORM, doc_pan, d.label, [d.document_id]))
            else:
                out.append(_discrepancy("pan_mismatch", "PAN number mismatch", "pan_number", form_pan, FORM, doc_pan, d.label, [d.document_id], "high",
                                        "The PAN on the card differs from the PAN entered on the form.", "Verify PAN card; correct the form if it was a typo."))
        if primary and primary.get("relationship_to_student") == "father" and d.value("father_name"):
            sim = name_similarity(primary["full_name"], d.value("father_name"))
            if sim < t.name_warn:
                out.append(_discrepancy("father_name_mismatch", "Father's name differs from co-applicant", "father_name", primary["full_name"], "Co-applicant (father) on form",
                                        d.value("father_name"), d.label, [d.document_id], "low", f"Father's name on PAN card differs from the co-applicant named as father (similarity {sim:.0%}).",
                                        "Confirm the relationship of the co-applicant.", sim, status="warn"))
    last4 = form.get("applicant_aadhaar_last4")
    for d in [x for x in student_docs if x.effective_type == "aadhaar"]:
        num = d.value("document_number")
        if last4 and num:
            if num[-4:] == last4:
                out.append(_ok("aadhaar_match", "Aadhaar (last 4 digits) consistent", "aadhaar_last4", last4, FORM, num[-4:], d.label, [d.document_id]))
            else:
                out.append(_discrepancy("aadhaar_mismatch", "Aadhaar number mismatch", "aadhaar_last4", last4, FORM, num[-4:], d.label, [d.document_id], "high",
                                        "The last four digits of the Aadhaar number differ from the form.", "Verify the Aadhaar document."))
    return out
