"""Stage 2 - document classification from OCR text.

A transparent, weighted-feature classifier: each document type has a set of regular-expression
features with weights (titles, issuer names, characteristic field labels and identifier formats).
The score is the sum of weights of matched features. Confidence combines the absolute evidence
strength with the margin over the runner-up type, so ambiguous documents get low confidence and are
routed to manual verification. Every decision carries the matched evidence for explainability.

The student's declared type is never used as an input - it is only compared afterwards.
"""
from __future__ import annotations

import re

from ai_engine.types import Classification

# (pattern, weight). Patterns are matched case-insensitively against normalised OCR text.
# Hindi equivalents sit in the same pattern as the English, so a bilingual heading is counted once.
FEATURES: dict[str, list[tuple[str, float]]] = {
    "pan_card": [
        (r"income\s*tax\s*department|आयकर\s*विभाग", 3.0),
        (r"permanent\s*account\s*number|स्थायी\s*लेखा\s*संख्या", 4.0),
        (r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", 2.5),
        (r"govt\.?\s*of\s*india|government\s*of\s*india", 0.5),
        (r"father'?s?\s*name", 0.5),
    ],
    "aadhaar": [
        (r"aadhaar|aadhar|adhaar|आधार\s*(?:संख्या|कार्ड|नंबर|नम्बर)|मेरा\s*आधार|मेरी\s*पहचान", 4.0),
        (r"unique\s*identification\s*authority|विशिष्ट\s*पहचान\s*प्राधिकरण", 4.0),
        (r"\b(?:\d{4}|X{4})\s(?:\d{4}|X{4})\s\d{4}\b", 2.5),
        (r"\bvid\b", 0.5),
        (r"\bdob\b|जन्म\s*तिथि", 1.0),
        (r"\b(?:male|female)\b|पुरुष|महिला", 1.0),
        (r"government\s*of\s*india", 0.5),
    ],
    "passport": [
        (r"\bpassport\b", 3.0),
        (r"republic\s*of\s*india", 2.0),
        (r"P<IND", 4.0),
        (r"place\s*of\s*issue", 1.5),
        (r"date\s*of\s*expiry", 1.5),
        (r"nationality", 1.0),
    ],
    "identity_proof": [
        (r"election\s*commission", 4.0),
        (r"elector'?s?\s*photo\s*identity", 4.0),
        (r"driving\s*licen[cs]e", 4.0),
        (r"identity\s*card", 2.0),
        (r"date\s*of\s*birth|\bdob\b", 0.5),
    ],
    "marksheet": [
        (r"mark\s*s?\s*sheet|statement\s*of\s*marks|marks\s*statement|अंक\s*-?\s*(?:पत्र|तालिका|सूची|विवरणिका)", 4.0),
        (r"marks\s*obtained|प्राप्तां?क|प्राप्त\s*अंक", 2.5),
        (r"maximum\s*marks|max\.?\s*marks|पूर्णां?क|अधिकतम\s*अंक", 2.0),
        (r"board\s*of\s*(?:secondary|higher\s*secondary|school)\s*education|central\s*board|शिक्षा\s*(?:परिषद|बोर्ड|मण्डल|मंडल)", 2.5),
        (r"roll\s*(?:no|number)|अनुक्रमां?क", 1.5),
        (r"grand\s*total|total\s*marks", 1.0),
        (r"result\s*[:\-]?\s*pass", 1.0),
    ],
    "transcript": [
        (r"\btranscript\b", 4.0),
        (r"\bcgpa\b|\bsgpa\b|grade\s*point\s*average", 3.0),
        (r"credits?\s*earned|credit\s*hours", 2.0),
        (r"semester", 1.0),
        (r"registrar|controller\s*of\s*examinations", 1.0),
    ],
    "admission_letter": [
        (r"admission\s*(?:letter|offer|confirmation)|offer\s*of\s*admission|letter\s*of\s*offer", 4.0),
        (r"pleased\s*to\s*(?:inform|offer)|congratulations", 2.0),
        (r"you\s*have\s*been\s*(?:admitted|selected|offered)", 2.5),
        (r"academic\s*(?:year|session)", 1.0),
        (r"programme|program|course\s*duration", 1.0),
        (r"commencement|reporting\s*date", 1.0),
    ],
    "fee_structure": [
        (r"fee\s*structure|fee\s*schedule|schedule\s*of\s*fees|estimated\s*(?:cost|expenses)", 4.0),
        (r"tuition\s*fee", 2.5),
        (r"hostel|accommodation", 1.0),
        (r"total\s*(?:fee|fees|estimated|cost)", 1.5),
        (r"examination\s*fee|library\s*fee|caution\s*deposit", 1.5),
    ],
    "income_certificate": [
        (r"income\s*certificate|आय\s*-?\s*प्रमाण\s*-?\s*पत्र", 5.0),
        (r"annual\s*income|वार्षिक\s*आय", 2.0),
        (r"tehsildar|revenue\s*department|sub[\-\s]*divisional|issuing\s*authority|mamlatdar|talati|तहसीलदार|राजस्व\s*विभाग|उप\s*-?\s*जिलाधिकारी", 2.5),
        (r"certified\s*that|this\s*is\s*to\s*certify|प्रमाणित\s*किया\s*जाता", 1.0),
        (r"from\s*all\s*sources|(?:समस्त|सभी)\s*स्रोतों", 1.5),
    ],
    "salary_slip": [
        (r"salary\s*slip|pay\s*slip|payslip|salary\s*statement", 5.0),
        (r"basic\s*(?:pay|salary)", 2.0),
        (r"gross\s*(?:earnings|salary|pay)", 2.0),
        (r"net\s*(?:pay|salary)", 2.0),
        (r"deductions|provident\s*fund|\bpf\b|\btds\b", 1.0),
        (r"employee\s*(?:id|code|name)", 1.0),
    ],
    "bank_statement": [
        (r"(?:bank\s*)?account\s*statement|statement\s*of\s*account", 5.0),
        (r"opening\s*balance|closing\s*balance", 2.5),
        (r"\bifsc\b", 2.0),
        (r"withdrawal|deposit|debit|credit", 1.0),
        (r"transaction\s*date|value\s*date|narration", 1.5),
    ],
    "supporting_certificate": [
        (r"certificate\s*of\s*(?:merit|achievement|participation|completion)", 4.0),
        (r"scholarship|award(?:ed)?", 2.0),
        (r"character\s*certificate|bonafide|migration\s*certificate|transfer\s*certificate|(?:जाति|निवास|चरित्र|स्थानान्तरण|स्थानांतरण)\s*-?\s*प्रमाण\s*-?\s*पत्र", 4.0),
        (r"this\s*is\s*to\s*certify|प्रमाणित\s*किया\s*जाता", 1.0),
    ],
}

STRONG_EVIDENCE = 6.0


def _normalise(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text)


def classify(text: str, min_confidence: float = 0.55) -> Classification:
    norm = _normalise(text or "")
    scores: dict[str, float] = {}
    evidence: dict[str, list[str]] = {}
    for doc_type, feats in FEATURES.items():
        s = 0.0
        ev: list[str] = []
        for pattern, weight in feats:
            flags = 0 if pattern.startswith(r"\b[A-Z]") or "P<IND" in pattern else re.IGNORECASE
            m = re.search(pattern, norm, flags)
            if m:
                s += weight
                ev.append(m.group(0).strip()[:60])
        scores[doc_type] = round(s, 2)
        evidence[doc_type] = ev

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top_type, top = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0

    if top < 2.5 or not norm.strip():
        return Classification("unknown", round(min(top / 10, 0.3), 3), scores, [], False)

    strength = min(1.0, top / STRONG_EVIDENCE)
    margin = (top - second) / top
    confidence = round(min(0.99, strength * (0.55 + 0.45 * margin)), 3)
    confident = confidence >= min_confidence
    return Classification(top_type if confident else "unknown", confidence, scores, evidence[top_type], confident) if confident else Classification(
        "unknown", confidence, scores, [f"best guess: {top_type}"] + evidence[top_type], False
    )


ID_TYPES = {"pan_card", "aadhaar", "passport", "identity_proof"}
ACADEMIC_TYPES = {"marksheet", "transcript"}
