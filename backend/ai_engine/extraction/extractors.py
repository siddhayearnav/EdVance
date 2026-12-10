"""Stage 3b - structured information extraction.

Rule-based extractors per document type. Each extractor searches the OCR text page by page for
labelled values (e.g. "Date of Birth: 14/03/2004") and characteristic patterns (PAN format,
Aadhaar number groups, money amounts). Every field records the value, a normalised value, a
confidence score, the source page and an extraction status. When a field cannot be found it is
returned with status `not_found` and value None - values are never invented.

Confidence = OCR confidence of the source page x reliability of the matching rule, reduced when the
captured value fails format validation.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from ai_engine.normalize import iso_date, normalize_id, normalize_name, parse_amount, parse_date
from ai_engine.types import ExtractedField, PageText

LABEL_RELIABILITY = 0.95
PATTERN_RELIABILITY = 0.85
HEURISTIC_RELIABILITY = 0.70

NAME_VALUE = r"([A-Za-z][A-Za-z .']{1,60}[A-Za-z])"
DATE_VALUE = r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[\s\-](?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[,\s\-]+\d{4}|\d{4}-\d{2}-\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4})"
AMOUNT_VALUE = r"((?:rs\.?|inr|₹)?\s*[\d,]+(?:\.\d{1,2})?\s*(?:/-)?\s*(?:lakhs?|lacs?)?)"
TEXT_VALUE = r"([^\n]{2,120})"


class Extractor:
    def __init__(self, pages: list[PageText], min_confidence: float):
        self.pages = pages
        self.min_conf = min_confidence

    def _field(self, name: str, raw: str | None, norm: str | None, page: PageText | None, reliability: float, evidence: str | None, valid: bool = True) -> ExtractedField:
        if raw is None or page is None:
            return ExtractedField(name, None, None, 0.0, None, "not_found")
        conf = round(page.confidence * reliability * (1.0 if valid else 0.5), 3)
        status = "extracted" if conf >= self.min_conf and valid else "low_confidence"
        return ExtractedField(name, raw.strip(), norm, conf, page.page, status, (evidence or "").strip()[:200])

    def labelled(self, name: str, labels: list[str], value_re: str, normaliser: Callable[[str], str | None] | None = None) -> ExtractedField:
        label_re = "|".join(labels)
        pattern = re.compile(rf"(?:{label_re})\s*(?:[:\-–]|\bis\b)?\s*{value_re}", re.IGNORECASE)
        for page in self.pages:
            for line in page.text.splitlines():
                m = pattern.search(line)
                if m:
                    raw = m.group(1).strip(" .,:;")
                    norm = normaliser(raw) if normaliser else raw
                    return self._field(name, raw, norm, page, LABEL_RELIABILITY, line, valid=norm is not None)
        return ExtractedField(name, None, None, 0.0, None, "not_found")

    def pattern(self, name: str, regex: str, normaliser: Callable[[str], str | None] | None = None, flags: int = 0, reliability: float = PATTERN_RELIABILITY) -> ExtractedField:
        rx = re.compile(regex, flags)
        for page in self.pages:
            m = rx.search(page.text)
            if m:
                raw = m.group(1) if m.groups() else m.group(0)
                norm = normaliser(raw) if normaliser else raw
                line = next((l for l in page.text.splitlines() if raw in l), raw)
                return self._field(name, raw, norm, page, reliability, line, valid=norm is not None)
        return ExtractedField(name, None, None, 0.0, None, "not_found")

    @staticmethod
    def first(*fields: ExtractedField) -> ExtractedField:
        found = [f for f in fields if f.status != "not_found"]
        if not found:
            return fields[0]
        return max(found, key=lambda f: f.confidence)


def _name(v: str) -> str | None:
    n = normalize_name(v)
    return n if n and 2 <= len(n) <= 60 else None


def _amount(v: str) -> str | None:
    a = parse_amount(v)
    return str(a) if a is not None and a > 0 else None


def _pct(v: str) -> str | None:
    try:
        p = float(v.replace("%", "").strip())
        return f"{p:.2f}" if 0 <= p <= 100 else None
    except ValueError:
        return None


def _num(v: str) -> str | None:
    try:
        return f"{float(v.replace(',', '')):.2f}"
    except ValueError:
        return None


def _year(v: str) -> str | None:
    m = re.search(r"(19|20)\d{2}", v)
    return m.group(0) if m else None


def _months(v: str) -> str | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(year|yr|month|semester)", v, re.IGNORECASE)
    if not m:
        return None
    n = float(m.group(1))
    unit = m.group(2).lower()
    months = n * 12 if unit.startswith("y") else n * 6 if unit.startswith("s") else n
    return str(int(months))


def _text(v: str) -> str | None:
    s = re.sub(r"\s+", " ", v).strip(" .,:;")
    return s or None


# ---------------------------------------------------------------- per-type extractors


def extract_identity(x: Extractor, doc_type: str) -> list[ExtractedField]:
    name = x.first(x.labelled("name", [r"\bname\b(?!\s*of)", r"given\s*name\(?s?\)?", r"holder'?s?\s*name"], NAME_VALUE, _name))
    dob = x.first(
        x.labelled("date_of_birth", [r"date\s*of\s*birth", r"\bd\.?o\.?b\.?\b", r"birth\s*date", r"year\s*of\s*birth"], DATE_VALUE, iso_date),
    )
    fields = [name, dob]
    gender = x.pattern("gender", r"\b(male|female|transgender)\b", lambda v: v.lower(), re.IGNORECASE, HEURISTIC_RELIABILITY)
    fields.append(gender)
    if doc_type == "pan_card":
        fields.append(x.pattern("document_number", r"\b([A-Z]{5}[0-9]{4}[A-Z])\b", normalize_id))
        fields.append(x.labelled("father_name", [r"father'?s?\s*name"], NAME_VALUE, _name))
    elif doc_type == "aadhaar":
        num = x.pattern("document_number", r"\b((?:\d{4}|X{4})\s(?:\d{4}|X{4})\s\d{4})\b", lambda v: "XXXXXXXX" + v.replace(" ", "")[-4:])
        fields.append(num)
        fields.append(x.labelled("address", [r"\baddress\b"], TEXT_VALUE, _text))
    elif doc_type == "passport":
        fields.append(x.first(x.labelled("document_number", [r"passport\s*(?:no|number)\.?"], r"([A-Z][0-9]{7})", normalize_id), x.pattern("document_number", r"\b([A-Z][0-9]{7})\b", normalize_id)))
        fields.append(x.labelled("expiry_date", [r"date\s*of\s*expiry", r"expiry\s*date", r"valid\s*until"], DATE_VALUE, iso_date))
        fields.append(x.labelled("address", [r"\baddress\b"], TEXT_VALUE, _text))
    else:
        fields.append(x.labelled("document_number", [r"(?:epic|licen[cs]e|card|id)\s*(?:no|number)\.?"], r"([A-Z0-9\-/]{6,20})", normalize_id))
        fields.append(x.labelled("address", [r"\baddress\b"], TEXT_VALUE, _text))
    return fields


def extract_academic(x: Extractor, doc_type: str) -> list[ExtractedField]:
    fields = [
        x.labelled("student_name", [r"(?:student'?s?|candidate'?s?)\s*name", r"name\s*of\s*(?:the\s*)?(?:student|candidate)", r"^\s*name"], NAME_VALUE, _name),
        x.labelled("institution", [r"(?:school|college|institution|institute|university)\s*(?:name)?(?=\s*[:\-])", r"name\s*of\s*(?:school|institution|college)"], TEXT_VALUE, _text),
        x.labelled("board_or_university", [r"\bboard\b(?=\s*[:\-])", r"university(?=\s*[:\-])"], TEXT_VALUE, _text),
        x.labelled("examination", [r"examination(?=\s*[:\-])", r"\bexam\b(?=\s*[:\-])", r"\bprogramme\b(?=\s*[:\-])", r"\bdegree\b(?=\s*[:\-])"], TEXT_VALUE, _text),
        x.labelled("marks_obtained", [r"(?:total\s*)?marks\s*obtained", r"grand\s*total(?:\s*obtained)?"], r"([\d,]+(?:\.\d+)?)", _num),
        x.labelled("max_marks", [r"(?:maximum|max\.?|total)\s*marks(?!\s*obtained)", r"out\s*of"], r"([\d,]+(?:\.\d+)?)", _num),
        x.labelled("percentage", [r"percentage", r"aggregate", r"\bpercent\b"], r"(\d{1,3}(?:\.\d{1,2})?)\s*%?", _pct),
        x.labelled("passing_year", [r"year\s*of\s*passing", r"passing\s*year", r"(?:examination\s*)?year", r"session"], r"((?:19|20)\d{2})", _year),
    ]
    if doc_type == "transcript":
        fields.append(x.labelled("cgpa", [r"\bcgpa\b", r"cumulative\s*gpa"], r"(\d{1,2}(?:\.\d{1,2})?)", _num))
    # derive percentage when not printed but marks are present (derivation is explicit, not invented)
    by = {f.field_name: f for f in fields}
    if by["percentage"].status == "not_found" and by["marks_obtained"].normalized_value and by["max_marks"].normalized_value:
        mo, mm = float(by["marks_obtained"].normalized_value), float(by["max_marks"].normalized_value)
        if mm > 0 and mo <= mm:
            conf = round(min(by["marks_obtained"].confidence, by["max_marks"].confidence) * 0.95, 3)
            by["percentage"].value = f"{mo / mm * 100:.2f}"
            by["percentage"].normalized_value = f"{mo / mm * 100:.2f}"
            by["percentage"].confidence = conf
            by["percentage"].source_page = by["marks_obtained"].source_page
            by["percentage"].status = "extracted" if conf >= x.min_conf else "low_confidence"
            by["percentage"].evidence = "derived from marks obtained / maximum marks"
    return fields


def _admission_status(x: Extractor) -> ExtractedField:
    """Provisional/conditional wording takes precedence over generic 'selected/admitted' wording."""
    provisional = x.pattern("admission_status", r"\b(provisional(?:ly)?\s*(?:admitted|admission|offer)?|conditional\s*offer|subject\s*to\s*(?:the\s*)?(?:submission|verification|fulfil))", lambda v: "provisional", re.IGNORECASE)
    if provisional.status != "not_found":
        return provisional
    return x.pattern(
        "admission_status",
        r"\b(admission\s*(?:is\s*)?confirmed|confirmed\s*admission|unconditional\s*offer|(?:have\s*been|are)\s*(?:admitted|selected))",
        lambda v: "confirmed",
        re.IGNORECASE,
    )


def extract_admission(x: Extractor) -> list[ExtractedField]:
    status = _admission_status(x)
    return [
        x.labelled("student_name", [r"(?:student'?s?|candidate'?s?|applicant'?s?)\s*name", r"\bdear\b", r"name\s*of\s*(?:the\s*)?(?:student|candidate)"], NAME_VALUE, _name),
        x.labelled("college", [r"(?:college|institute|institution)\s*(?:name)?(?=\s*[:\-])", r"name\s*of\s*(?:the\s*)?institut(?:e|ion)"], TEXT_VALUE, _text),
        x.labelled("university", [r"(?:affiliated\s*(?:to|with)\s*)?university(?=\s*[:\-])", r"affiliated\s*to"], TEXT_VALUE, _text),
        x.labelled("course", [r"(?:course|programme|program)\s*(?:name)?(?=\s*[:\-])", r"admitted\s*to\s*the"], TEXT_VALUE, _text),
        status,
        x.labelled("course_duration_months", [r"(?:course\s*|programme\s*|program\s*)?duration"], r"([\d.]+\s*(?:years?|yrs?|months?|semesters?))", _months),
        x.labelled("start_date", [r"commencement(?:\s*date)?", r"(?:course\s*)?start\s*date", r"reporting\s*date", r"classes\s*begin"], DATE_VALUE, iso_date),
        x.labelled("letter_date", [r"^\s*date", r"date\s*of\s*issue", r"issued\s*on"], DATE_VALUE, iso_date),
    ]


def extract_income(x: Extractor) -> list[ExtractedField]:
    return [
        x.labelled("holder_name", [r"(?:certified\s*that\s*)?(?:shri|smt|mr|mrs|ms)\.?", r"name(?:\s*of\s*(?:the\s*)?(?:applicant|holder))?(?=\s*[:\-])"], NAME_VALUE, _name),
        x.labelled("annual_income", [r"annual\s*income(?:\s*from\s*all\s*sources)?", r"total\s*income", r"income\s*of\s*rs"], AMOUNT_VALUE, _amount),
        x.labelled("certificate_date", [r"^\s*date", r"date\s*of\s*issue", r"issued\s*on"], DATE_VALUE, iso_date),
        x.labelled("issuing_authority", [r"issuing\s*authority", r"issued\s*by"], TEXT_VALUE, _text),
        x.labelled("certificate_number", [r"certificate\s*(?:no|number)\.?"], r"([A-Z0-9/\-]{4,30})", normalize_id),
    ]


def extract_fee(x: Extractor) -> list[ExtractedField]:
    return [
        x.labelled("institution", [r"(?:college|institute|institution|university)\s*(?:name)?(?=\s*[:\-])", r"name\s*of\s*(?:the\s*)?institut(?:e|ion)"], TEXT_VALUE, _text),
        x.labelled("course", [r"(?:course|programme|program)\s*(?:name)?(?=\s*[:\-])"], TEXT_VALUE, _text),
        x.labelled("tuition_fee", [r"(?:total\s*)?tuition\s*fees?(?:\s*\(total\))?"], AMOUNT_VALUE, _amount),
        x.labelled("hostel_fee", [r"hostel(?:\s*(?:and|&)\s*mess)?\s*(?:fees?|charges)?", r"accommodation"], AMOUNT_VALUE, _amount),
        x.labelled("other_fees", [r"other\s*(?:fees|charges|expenses)", r"miscellaneous"], AMOUNT_VALUE, _amount),
        x.labelled("total_expenses", [r"total\s*(?:estimated\s*)?(?:expenses|cost|fees?\s*payable|fees?)", r"grand\s*total"], AMOUNT_VALUE, _amount),
        x.labelled("academic_year", [r"academic\s*(?:year|session)"], r"((?:19|20)\d{2}\s*[-–/]\s*(?:\d{2}|\d{4}))", _text),
    ]


def extract_salary(x: Extractor) -> list[ExtractedField]:
    return [
        x.labelled("employee_name", [r"employee\s*name", r"\bname\b(?=\s*[:\-])"], NAME_VALUE, _name),
        x.labelled("employer", [r"(?:company|employer|organi[sz]ation)\s*(?:name)?(?=\s*[:\-])"], TEXT_VALUE, _text),
        x.labelled("pay_period", [r"pay\s*period", r"salary\s*for(?:\s*the\s*month\s*of)?", r"month"], r"([A-Za-z]+[\s\-,]*\d{4})", _text),
        x.labelled("gross_pay", [r"gross\s*(?:earnings|salary|pay)"], AMOUNT_VALUE, _amount),
        x.labelled("net_pay", [r"net\s*(?:pay|salary)(?:\s*payable)?", r"take\s*home"], AMOUNT_VALUE, _amount),
    ]


def extract_bank(x: Extractor) -> list[ExtractedField]:
    return [
        x.labelled("account_holder", [r"account\s*(?:holder|name)", r"customer\s*name", r"\bname\b(?=\s*[:\-])"], NAME_VALUE, _name),
        x.labelled("bank_name", [r"bank\s*name", r"branch"], TEXT_VALUE, _text),
        x.labelled("account_number", [r"account\s*(?:no|number)\.?"], r"([X\d\-\s]{6,20}\d)", lambda v: "XXXX" + re.sub(r"\D", "", v)[-4:] if re.sub(r"\D", "", v) else None),
        x.labelled("statement_period", [r"statement\s*period", r"period"], r"([^\n]{6,60})", _text),
        x.labelled("closing_balance", [r"closing\s*balance"], AMOUNT_VALUE, _amount),
    ]


def extract_supporting(x: Extractor) -> list[ExtractedField]:
    return [
        x.labelled("name", [r"(?:awarded\s*to|presented\s*to|certify\s*that|\bname\b)(?=\s*[:\-]?)"], NAME_VALUE, _name),
        x.labelled("issue_date", [r"^\s*date", r"date\s*of\s*issue"], DATE_VALUE, iso_date),
    ]


EXTRACTION_SCHEMA: dict[str, list[str]] = {
    "pan_card": ["name", "date_of_birth", "document_number", "father_name"],
    "aadhaar": ["name", "date_of_birth", "document_number", "address", "gender"],
    "passport": ["name", "date_of_birth", "document_number", "expiry_date", "gender"],
    "identity_proof": ["name", "date_of_birth", "document_number", "address"],
    "marksheet": ["student_name", "institution", "examination", "marks_obtained", "max_marks", "percentage", "passing_year"],
    "transcript": ["student_name", "institution", "examination", "percentage", "passing_year"],
    "admission_letter": ["student_name", "college", "university", "course", "admission_status", "course_duration_months"],
    "income_certificate": ["holder_name", "annual_income", "certificate_date", "issuing_authority"],
    "fee_structure": ["institution", "course", "tuition_fee", "other_fees", "total_expenses"],
    "salary_slip": ["employee_name", "employer", "net_pay", "pay_period"],
    "bank_statement": ["account_holder", "bank_name", "closing_balance"],
    "supporting_certificate": ["name"],
}


def extract_fields(doc_type: str, pages: list[PageText], min_confidence: float = 0.6) -> dict[str, ExtractedField]:
    x = Extractor(pages, min_confidence)
    if doc_type in ("pan_card", "aadhaar", "passport", "identity_proof"):
        fields = extract_identity(x, doc_type)
    elif doc_type in ("marksheet", "transcript"):
        fields = extract_academic(x, doc_type)
    elif doc_type == "admission_letter":
        fields = extract_admission(x)
    elif doc_type == "income_certificate":
        fields = extract_income(x)
    elif doc_type == "fee_structure":
        fields = extract_fee(x)
    elif doc_type == "salary_slip":
        fields = extract_salary(x)
    elif doc_type == "bank_statement":
        fields = extract_bank(x)
    elif doc_type == "supporting_certificate":
        fields = extract_supporting(x)
    else:
        return {}
    return {f.field_name: f for f in fields}


__all__ = ["extract_fields", "EXTRACTION_SCHEMA", "parse_date"]
