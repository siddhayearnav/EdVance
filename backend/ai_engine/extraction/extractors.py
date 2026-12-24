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
from dataclasses import replace

from ai_engine.normalize import ascii_digits, iso_date, normalize_id, normalize_name, parse_amount, parse_date
from ai_engine.types import ExtractedField, PageText

LABEL_RELIABILITY = 0.95
PATTERN_RELIABILITY = 0.85
HEURISTIC_RELIABILITY = 0.70

BELOW_LABEL_RELIABILITY = 0.90

# Note: \b and \w treat Hindi vowel signs as non-letters, so Hindi patterns below avoid them.
NAME_VALUE = r"([A-Za-z][A-Za-z .']{1,60}[A-Za-z]|[\u0904-\u0939][\u0900-\u0963 .]{1,60})"
# Where a name ends inside a sentence: "Shri Rajesh Sharma son of Shri Mohan Lal, resident of ..."
NAME_END = re.compile(r"\s+(?:[sdwc]\s*/\s*o\b|son\s+of|daughter\s+of|wife\s+of|resident\s+of|r/o\b|has\b|having\b|is\b|पुत्र|पुत्री|पत्नी|आत्मज|आत्मजा|सुपुत्र|सुपुत्री|निवासी|पिता|ने(?=\s|$)|की(?=\s|$)|के(?=\s|$)|का(?=\s|$)).*", re.IGNORECASE)
OTHER_PERSON = re.compile(r"father|mother|guardian|husband|spouse|पिता|माता|पति|अभिभावक", re.IGNORECASE)
LABEL_WORD = re.compile(r"\b(?:name|date|birth|father|mother|address|number|signature|card|department|government|govt|india|authority)\b|नाम|तारीख|तिथि|पिता|हस्ताक्षर|सरकार|विभाग", re.IGNORECASE)
DATE_VALUE = r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[\s\-](?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[,\s\-]+\d{4}|\d{4}-\d{2}-\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4})"
# Tesseract has no ₹ and prints it as a stray symbol such as % or =. A number that runs on ("8.00,000") is
# left unread rather than cut short.
AMOUNT_VALUE = r"(?:[%=*#&?~]\s*)?((?:rs\.?|inr|₹|रु(?:पये|पए)?[.,]?)?\s*\d[\d,]*(?:\.\d{1,2})?(?![.,]?\d)\s*(?:/-)?\s*(?:lakhs?|lacs?)?)"
DIGIT_GROUPS = re.compile(r"\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d)")
TEXT_VALUE = r"([^\n]{2,120})"


class Extractor:
    def __init__(self, pages: list[PageText], min_confidence: float):
        self.pages = [replace(p, text=ascii_digits(p.text)) for p in pages]
        # Tesseract confuses similar Hindi numerals (२ with १ or ९) without lowering its confidence, so values
        # printed that way are always marked for a person to confirm.
        self._hindi_numeral_lines = [ascii_digits(line) for p in pages for line in p.text.splitlines() if ascii_digits(line) != line]
        self.min_conf = min_confidence

    def _field(self, name: str, raw: str | None, norm: str | None, page: PageText | None, reliability: float, evidence: str | None, valid: bool = True) -> ExtractedField:
        if raw is None or page is None:
            return ExtractedField(name, None, None, 0.0, None, "not_found")
        hindi_numerals = bool(re.search(r"\d", raw)) and any(raw in line for line in self._hindi_numeral_lines)
        conf = round(page.confidence * reliability * (1.0 if valid else 0.5) * (0.6 if hindi_numerals else 1.0), 3)
        status = "extracted" if conf >= self.min_conf and valid and not hindi_numerals else "low_confidence"
        return ExtractedField(name, raw.strip(), norm, conf, page.page, status, (evidence or "").strip()[:200])

    def labelled(self, name: str, labels: list[str], value_re: str, normaliser: Callable[[str], str | None] | None = None, *,
                 below: bool = False, skip: re.Pattern | None = None) -> ExtractedField:
        """Find `label: value`. With `below`, also accept a value alone on the line under its label, as identity
        cards print it. Lines matching `skip` are ignored (so "Father's Name" is never read as "Name")."""
        label_re = "|".join(labels)
        same_line = re.compile(rf"(?:{label_re})\s*(?:[:;\-–]+|\bis\b)?\s*{value_re}", re.IGNORECASE)
        label_only = re.compile(rf"(?:{label_re})\W*$", re.IGNORECASE)
        whole_line = re.compile(rf"\W*{value_re}\W*", re.IGNORECASE)
        for page in self.pages:
            lines = [line for line in page.text.splitlines() if line.strip()]
            for i, line in enumerate(lines):
                if skip and skip.search(line):
                    continue
                m, reliability, evidence = same_line.search(line), LABEL_RELIABILITY, line
                if not m and below and i + 1 < len(lines) and label_only.search(line) and not LABEL_WORD.search(lines[i + 1]):
                    m, reliability, evidence = whole_line.fullmatch(lines[i + 1]), BELOW_LABEL_RELIABILITY, f"{line} / {lines[i + 1]}"
                if m:
                    raw = m.group(1).strip(" .,:;")
                    norm = normaliser(raw) if normaliser else raw
                    return self._field(name, raw, norm, page, reliability, evidence, valid=norm is not None)
        return ExtractedField(name, None, None, 0.0, None, "not_found")

    def person(self, name: str, labels: list[str], *, below: bool = False, skip: re.Pattern | None = None) -> ExtractedField:
        f = self.labelled(name, labels, NAME_VALUE, _name, below=below, skip=skip)
        if f.value:
            f.value = NAME_END.sub("", f.value).strip(" .")
            if re.search(r"\b[A-Z][a-z]", f.value):  # "Meera lyer": in most fonts a capital I looks like a small l
                f.value = re.sub(r"\bl(?=[a-z])", "I", f.value)
                f.normalized_value = _name(f.value)
        return f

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
    n = normalize_name(NAME_END.sub("", v))
    return n if n and 2 <= len(n) <= 60 else None


def _pan(v: str) -> str | None:
    n = normalize_id(re.sub(r"[}\]]$", "J", v.strip())) or ""  # Tesseract reads a final J as a bracket
    if len(n) == 11 and n[-1] == n[-2]:  # OCR sometimes doubles the last letter ("1234kK")
        n = n[:-1]
    return n if len(n) == 10 else None


def _amount(v: str) -> str | None:
    number = re.search(r"\d[\d,]*", v)
    if number and "," in number.group(0).strip(",") and not DIGIT_GROUPS.fullmatch(number.group(0).strip(",")):
        return None  # e.g. "9,60": the last digits were lost, so the value cannot be trusted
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


def _aadhaar_name(x: Extractor) -> ExtractedField:
    """Aadhaar cards print the holder's name without a label, just above the date of birth."""
    for page in x.pages:
        lines = [line for line in page.text.splitlines() if line.strip()]
        born = next((i for i, line in enumerate(lines) if re.search(r"\bd\.?o\.?b\b|birth|जन्म", line, re.IGNORECASE)), None)
        for line in reversed(lines[max((born or 0) - 3, 0):born or 0]):
            m = re.fullmatch(r"\W*([A-Za-z]{2,}(?: [A-Za-z.]+){1,3})\W*", line)
            if m and not LABEL_WORD.search(line):
                return x._field("name", m.group(1), _name(m.group(1)), page, HEURISTIC_RELIABILITY, line)
    return ExtractedField("name", None, None, 0.0, None, "not_found")


def extract_identity(x: Extractor, doc_type: str) -> list[ExtractedField]:
    name = x.person("name", [r"\bname\b(?!\s*of)", r"given\s*name\(?s?\)?", r"holder'?s?\s*name", r"नाम(?=\s*[:\-–])"], below=True, skip=OTHER_PERSON)
    if doc_type == "aadhaar" and name.status == "not_found":
        name = _aadhaar_name(x)
    dob = x.labelled("date_of_birth", [r"date\s*of\s*birth", r"\bd\.?o\.?b\.?\b", r"birth\s*date", r"year\s*of\s*birth", r"जन्म\s*(?:की\s*)?(?:तिथि|तारीख|दिनांक)"], DATE_VALUE, iso_date, below=True)
    fields = [name, dob]
    gender = x.pattern("gender", r"\b(male|female|transgender)\b", lambda v: v.lower(), re.IGNORECASE, HEURISTIC_RELIABILITY)
    fields.append(gender)
    if doc_type == "pan_card":
        fields.append(x.pattern("document_number", r"\b([A-Z]{5} ?(?:[0-9] ?){4}(?:[A-Za-z]{1,2}\b|[}\]](?!\S)))", _pan))
        fields.append(x.person("father_name", [r"father'?s?\s*name", r"पिता\s*का\s*नाम(?=\s*[:\-–])"], below=True))
    elif doc_type == "aadhaar":
        num = x.pattern("document_number", r"(?<!\d )\b((?:\d{4}|X{4}) (?:\d{4}|X{4}) \d{4})\b(?! \d{4})", lambda v: "XXXXXXXX" + v.replace(" ", "")[-4:])
        if num.status == "not_found":  # OCR can put a space inside a group: "1111 0000 7 395"
            num = x.pattern("document_number", r"(?<![\d+])(?<!\d )((?:\d ?){11}\d)(?! ?\d)", lambda v: "XXXXXXXX" + v.replace(" ", "")[-4:], reliability=HEURISTIC_RELIABILITY)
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
        x.person("student_name", [r"(?:student'?s?|candidate'?s?)\s*name", r"name\s*of\s*(?:the\s*)?(?:student|candidate)", r"certify\s*that", r"^\s*name", r"(?:परीक्षार्थी|विद्यार्थी|छात्रा?|अभ्यर्थी)\s*का\s*नाम"]),
        x.labelled("institution", [r"(?:school|college|institution|institute|university)\s*(?:name)?(?=\s*[:\-])", r"name\s*of\s*(?:school|institution|college)", r"विद्यालय\s*/\s*school", r"विद्यालय\s*का\s*नाम"], TEXT_VALUE, _text),
        x.labelled("board_or_university", [r"\bboard\b(?=\s*[:\-])", r"university(?=\s*[:\-])"], TEXT_VALUE, _text),
        x.labelled("examination", [r"examination(?=\s*[:\-])", r"\bexam\b(?=\s*[:\-])", r"\bprogramme\b(?=\s*[:\-])", r"\bdegree\b(?=\s*[:\-])"], TEXT_VALUE, _text),
        x.labelled("marks_obtained", [r"(?:total\s*)?marks\s*obtained", r"grand\s*total(?:\s*obtained)?", r"प्राप्तां?क", r"प्राप्त\s*अंक"], r"([\d,]+(?:\.\d+)?)", _num),
        x.labelled("max_marks", [r"(?:maximum|max\.?|total)\s*marks(?!\s*obtained)", r"out\s*of", r"पूर्णां?क", r"अधिकतम\s*अंक"], r"([\d,]+(?:\.\d+)?)", _num),
        x.labelled("percentage", [r"percentage", r"aggregate", r"\bpercent\b", r"प्रतिशत"], r"(\d{1,3}(?:\.\d{1,2})?)(?![\d.,:;])\s*%?", _pct),
        x.labelled("passing_year", [r"year\s*of\s*passing", r"passing\s*year", r"(?:examination\s*)?year", r"examination,?", r"session", r"परीक्षा\s*(?:वर्ष)?", r"उत्तीर्ण\s*वर्ष"], r"((?:19|20)\d{2})", _year),
    ]
    if doc_type == "transcript":
        fields.append(x.labelled("cgpa", [r"\bcgpa\b", r"cumulative\s*gpa"], r"(\d{1,2}(?:\.\d{1,2})?)", _num))
    obtained, maximum = fields[4], fields[5]
    if obtained.normalized_value and maximum.normalized_value and float(obtained.normalized_value) > float(maximum.normalized_value):
        for f in (obtained, maximum):  # one of them was misread, e.g. "5.00" for 500
            f.status, f.confidence = "low_confidence", round(f.confidence * 0.5, 3)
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
        x.person("student_name", [r"(?:student'?s?|candidate'?s?|applicant'?s?)\s*name", r"\bdear\b", r"name\s*of\s*(?:the\s*)?(?:student|candidate)"]),
        x.labelled("college", [r"(?:college|institute|institution)\s*(?:name)?(?=\s*[:\-])", r"name\s*of\s*(?:the\s*)?institut(?:e|ion)"], TEXT_VALUE, _text),
        x.labelled("university", [r"(?:affiliated\s*(?:to|with)\s*)?university(?=\s*[:\-])", r"affiliated\s*to"], TEXT_VALUE, _text),
        x.labelled("course", [r"(?:course|programme|program)\s*(?:name)?(?=\s*[:\-])", r"admitted\s*to\s*the"], TEXT_VALUE, _text),
        status,
        x.labelled("course_duration_months", [r"(?:course\s*|programme\s*|program\s*)?duration"], r"([\d.]+\s*(?:years?|yrs?|months?|semesters?))", _months),
        x.labelled("start_date", [r"commencement(?:\s*date)?", r"(?:course\s*)?start\s*date", r"reporting\s*date", r"classes\s*begin"], DATE_VALUE, iso_date),
        x.labelled("letter_date", [r"^\s*date", r"date\s*of\s*issue", r"issued\s*on"], DATE_VALUE, iso_date),
    ]


def _income(x: Extractor) -> ExtractedField:
    f = x.labelled("annual_income", [r"annual\s*income(?:\s*from\s*all\s*sources)?", r"total\s*income", r"income\s*of\s*rs", r"वार्षिक\s*आय"], AMOUNT_VALUE, _amount)
    if f.status == "extracted":
        return f
    # Inside a sentence the amount can come later or on the next line. Require a currency mark so that a
    # year ("annual income for 2025-26 is Rs. ...") is never taken for the amount.
    sentence = x.pattern("annual_income", r"(?:annual\s*income|वार्षिक\s*आय)[^₹]{0,120}?(?:\brs\b\.?|\binr\b|₹|रु(?:पये|पए)?[.,]?)\s*:?\s*(\d[\d,]{3,}(?:\.\d{1,2})?)", _amount, re.IGNORECASE)
    return sentence if sentence.status != "not_found" else f


def extract_income(x: Extractor) -> list[ExtractedField]:
    return [
        x.person("holder_name", [r"(?:certified\s*that\s*)?(?:shri|smt|mr|mrs|ms)\.?", r"name(?:\s*of\s*(?:the\s*)?(?:applicant|holder))?(?=\s*[:\-])",
                               r"जाता\s*है\s*कि", r"(?:आवेदक|प्रार्थी|धारक)\s*का\s*नाम"], skip=re.compile(r"(?:father|mother|husband)'?s?\s*name|(?:पिता|माता|पति)\s*का\s*नाम", re.IGNORECASE)),
        _income(x),
        x.labelled("certificate_date", [r"^\s*date", r"date\s*of\s*issue", r"issued\s*on", r"जारी\s*(?:करने|होने)?\s*(?:का|की)?\s*(?:दिनांक|तिथि|तारीख)", r"^\s*दिनांक", r"(?<!वैधता )दिनांक(?=\s*[:;])"], DATE_VALUE, iso_date),
        x.labelled("issuing_authority", [r"issuing\s*authority", r"issued\s*by", r"जारीकर्ता\s*(?:अधिकारी|प्राधिकारी)?"], TEXT_VALUE, _text),
        x.labelled("certificate_number", [r"certificate\s*(?:no|number)\.?", r"प्रमाण\s*-?\s*पत्र\s*(?:क्रमांक|संख्या)"], r"([A-Z0-9/\-]{4,30})", normalize_id),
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
        x.person("employee_name", [r"employee\s*name", r"\bname\b(?=\s*[:\-])"]),
        x.labelled("employer", [r"(?:company|employer|organi[sz]ation)\s*(?:name)?(?=\s*[:\-])"], TEXT_VALUE, _text),
        x.labelled("pay_period", [r"pay\s*period", r"salary\s*for(?:\s*the\s*month\s*of)?", r"month"], r"([A-Za-z]+[\s\-,]*\d{4})", _text),
        x.labelled("gross_pay", [r"gross\s*(?:earnings|salary|pay)"], AMOUNT_VALUE, _amount),
        x.labelled("net_pay", [r"net\s*(?:pay|salary)(?:\s*payable)?", r"take\s*home"], AMOUNT_VALUE, _amount),
    ]


def extract_bank(x: Extractor) -> list[ExtractedField]:
    return [
        x.person("account_holder", [r"account\s*(?:holder|name)", r"customer\s*name", r"\bname\b(?=\s*[:\-])"]),
        x.labelled("bank_name", [r"bank\s*name", r"branch"], TEXT_VALUE, _text),
        x.labelled("account_number", [r"account\s*(?:no|number)\.?"], r"([X\d\-\s]{6,20}\d)", lambda v: "XXXX" + re.sub(r"\D", "", v)[-4:] if re.sub(r"\D", "", v) else None),
        x.labelled("statement_period", [r"statement\s*period", r"period"], r"([^\n]{6,60})", _text),
        x.labelled("closing_balance", [r"closing\s*balance"], AMOUNT_VALUE, _amount),
    ]


def extract_supporting(x: Extractor) -> list[ExtractedField]:
    return [
        x.person("name", [r"(?:awarded\s*to|presented\s*to|certify\s*that|\bname\b)(?=\s*[:\-]?)"]),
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
