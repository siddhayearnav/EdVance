"""Deterministic normalisation and comparison helpers used by extraction and cross-validation."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from rapidfuzz import fuzz

HONORIFICS = {"MR", "MRS", "MS", "MISS", "SHRI", "SMT", "KUM", "KUMARI", "DR", "PROF", "SRI", "MASTER"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


HONORIFICS_HI = {"श्री", "श्रीमती", "सुश्री", "कुमारी", "डॉ", "स्व"}

_DEVANAGARI_LETTER = re.compile(r"[\u0904-\u0939\u0958-\u0961]")
_DEVANAGARI_DIGITS = {0x0966 + i: str(i) for i in range(10)}


def has_devanagari(text: str | None) -> bool:
    return bool(text and _DEVANAGARI_LETTER.search(text))


def ascii_digits(text: str) -> str:
    """Hindi documents may print numbers as ०-९; everything downstream expects 0-9."""
    return text.translate(_DEVANAGARI_DIGITS)


def normalize_name(name: str | None) -> str | None:
    """Upper-case the name and drop titles. A Hindi name stays in Hindi: spelling it in English would be a guess."""
    if not name:
        return None
    if has_devanagari(name):
        s = re.sub(r"[^\u0900-\u0963\s]", " ", unicodedata.normalize("NFC", name))
        return " ".join(t for t in s.split() if t not in HONORIFICS_HI) or None
    s = re.sub(r"[^A-Za-z\s]", " ", name).upper()
    tokens = [t for t in s.split() if t not in HONORIFICS]
    return " ".join(tokens) or None


_CONSONANTS_HI = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
                          "k k g g n c c j j n t t d d n t t d d n p p b b m i r l v s s s h l".split()))
_VOWELS_HI = {"इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "i", "ओ": "o", "औ": "u",
              "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "i", "ो": "o", "ौ": "u", "ं": "n", "ँ": "n"}


def _sound(word: str) -> str:
    """A rough sound key that Hindi and English spellings of the same name share, e.g. राजेश / RAJESH -> rjes.

    The vowel 'a' is dropped because Hindi does not write it consistently, and aspirated letters are
    merged. The key is therefore only good enough to say "probably the same name", never "the same".
    """
    if has_devanagari(word):
        out = "".join(_CONSONANTS_HI.get(c) or _VOWELS_HI.get(c, "") for c in unicodedata.normalize("NFD", word))
    else:
        out = word.lower()
        for old, new in (("ee", "i"), ("oo", "u"), ("x", "ks"), ("ph", "p"), ("ck", "k"), ("w", "v"), ("z", "j"), ("f", "p"), ("q", "k"), ("y", "i")):
            out = out.replace(old, new)
        out = re.sub(r"(?<=[bcdgjkpst])h", "", out).replace("a", "")
    return re.sub(r"(.)\1+", r"\1", out)


CROSS_SCRIPT_MAX = 0.96  # below the default name_pass tolerance: a match by sound always goes to a person


def _cross_script_similarity(a: str, b: str) -> float:
    ka, kb = [k for k in map(_sound, a.split()) if k], [k for k in map(_sound, b.split()) if k]
    if not ka or not kb:
        return 0.0
    short, long_ = sorted((ka, kb), key=len)
    # Every part of the shorter name must have a counterpart, so a shared surname alone is not a match.
    worst = min(max(fuzz.ratio(s, l) for l in long_) for s in short) / 100
    return round(min(worst, CROSS_SCRIPT_MAX, 0.85 if len(short) == 1 < len(long_) else 1.0), 3)


def name_similarity(a: str | None, b: str | None) -> float:
    """0..1 similarity robust to token order, initials and middle names."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if has_devanagari(na) != has_devanagari(nb):
        return _cross_script_similarity(na, nb)
    ta, tb = na.split(), nb.split()
    # Initials handling: "R KUMAR" vs "RAHUL KUMAR"
    def expand(short: list[str], long: list[str]) -> list[str]:
        out = []
        for t in short:
            if len(t) == 1:
                match = next((l for l in long if l.startswith(t)), t)
                out.append(match)
            else:
                out.append(t)
        return out

    ta2, tb2 = expand(ta, tb), expand(tb, ta)
    sa, sb = set(ta2), set(tb2)
    if sa == sb:
        return 1.0
    short, long_ = (sa, sb) if len(sa) <= len(sb) else (sb, sa)
    if len(short) >= 2 and short <= long_:
        return 0.97  # same name with an extra middle name / surname part
    token_set = fuzz.token_set_ratio(" ".join(ta2), " ".join(tb2)) / 100
    token_sort = fuzz.token_sort_ratio(" ".join(ta2), " ".join(tb2)) / 100
    # token_set rewards a full subset match (missing middle name); weight it slightly lower
    return round(max(token_sort, token_set * 0.95), 3)


# Aadhaar numbers (12 digits) and virtual IDs (16), including digits that OCR spaced out
_AADHAAR_NUMBER = re.compile(r"(?<![\d/.\-])((?:\d[ \-]?){8}(?:(?:\d[ \-]?){4})?)((?:\d ?){3}\d)(?![\d/.])")


def mask_aadhaar(text: str) -> str:
    """Keep only the last four digits, as the application promises and UIDAI rules expect."""
    return _AADHAAR_NUMBER.sub(lambda m: re.sub(r"\d", "X", m.group(1)) + m.group(2), ascii_digits(text))


def mask_labelled_aadhaar(text: str) -> str:
    """The same for other documents, only on lines that mention Aadhaar, so account and phone numbers survive."""
    return "\n".join(mask_aadhaar(line) if re.search(r"aadha?ar|\buid\b|आधार", line, re.IGNORECASE) else line for line in text.split("\n"))


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    v = value.strip().replace(",", " ")
    v = re.sub(r"\s+", " ", v)
    fmts = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y", "%d/%m/%y", "%d-%b-%Y", "%d-%B-%Y"]
    for f in fmts:
        try:
            d = datetime.strptime(v, f).date()
            if 1900 <= d.year <= 2100:
                return d
        except ValueError:
            continue
    return None


def iso_date(value: str | None) -> str | None:
    d = parse_date(value)
    return d.isoformat() if d else None


def parse_amount(value: str | None) -> Decimal | None:
    """Parse Indian/International money strings: 'Rs. 4,50,000', '₹ 12.5 lakh', 'INR 1,20,000/-'."""
    if value is None:
        return None
    s = str(value).lower().replace("₹", " ").replace("रु.", " ").replace("रु", " ").replace("inr", " ").replace("rs.", " ").replace("rs", " ")
    s = s.replace("/-", " ").strip()
    mult = Decimal(1)
    if re.search(r"\b(lakh|lakhs|lac|lacs)\b", s):
        mult = Decimal(100000)
    elif re.search(r"\b(crore|crores|cr)\b", s):
        mult = Decimal(10000000)
    m = re.search(r"\d[\d,]*(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return (Decimal(m.group(0).replace(",", "")) * mult).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


ORG_STOPWORDS = {"THE", "OF", "AND", "FOR", "&", "INSTITUTE", "COLLEGE", "UNIVERSITY", "SCHOOL", "OF", "LTD", "PVT"}


def normalize_org(name: str | None) -> str | None:
    if not name:
        return None
    s = re.sub(r"[^A-Za-z0-9&\s]", " ", name).upper()
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def org_similarity(a: str | None, b: str | None) -> float:
    na, nb = normalize_org(a), normalize_org(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    core_a = " ".join(t for t in na.split() if t not in ORG_STOPWORDS)
    core_b = " ".join(t for t in nb.split() if t not in ORG_STOPWORDS)
    full = fuzz.token_set_ratio(na, nb) / 100
    core = fuzz.token_set_ratio(core_a, core_b) / 100 if core_a and core_b else full
    return round(min(full, core) if core_a and core_b else full, 3)


COURSE_ALIASES = {
    r"\bB\.?\s*TECH\b": "BACHELOR OF TECHNOLOGY",
    r"\bM\.?\s*TECH\b": "MASTER OF TECHNOLOGY",
    r"\bB\.?\s*E\b\.?": "BACHELOR OF ENGINEERING",
    r"\bMBA\b": "MASTER OF BUSINESS ADMINISTRATION",
    r"\bBBA\b": "BACHELOR OF BUSINESS ADMINISTRATION",
    r"\bB\.?\s*SC\b": "BACHELOR OF SCIENCE",
    r"\bM\.?\s*SC\b": "MASTER OF SCIENCE",
    r"\bMS\b": "MASTER OF SCIENCE",
    r"\bMBBS\b": "BACHELOR OF MEDICINE AND BACHELOR OF SURGERY",
    r"\bB\.?\s*COM\b": "BACHELOR OF COMMERCE",
    r"\bCSE\b": "COMPUTER SCIENCE AND ENGINEERING",
}


def normalize_course(name: str | None) -> str | None:
    if not name:
        return None
    s = name.upper()
    for pat, rep in COURSE_ALIASES.items():
        s = re.sub(pat, rep, s)
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    s = s.replace(" IN ", " ")
    return re.sub(r"\s+", " ", s).strip() or None


def course_similarity(a: str | None, b: str | None) -> float:
    na, nb = normalize_course(a), normalize_course(b)
    if not na or not nb:
        return 0.0
    return round(fuzz.token_set_ratio(na, nb) / 100, 3)


def normalize_id(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"[^A-Z0-9]", "", value.upper()) or None
