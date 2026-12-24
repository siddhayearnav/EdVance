"""Stage 4 - completeness checking against a configurable document checklist.

Requirements come from the `loan_requirements` table (admin-configurable, per loan product). Each
requirement can be mandatory, optional, or conditional on the application context. A requirement is
satisfied only by documents whose *classified* type (or a manager-verified type) is accepted - the
category chosen by the student is not trusted.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from ai_engine.classification.classifier import ID_TYPES
from ai_engine.normalize import parse_date
from ai_engine.types import DocumentData, Finding

UNREADABLE_TEXT_CHARS = 30
LOW_OCR_CONFIDENCE = 0.55
DATE_FIELDS_FOR_RECENCY = ("certificate_date", "letter_date", "issue_date")


def _get(ctx: dict, path: str) -> Any:
    cur: Any = ctx
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def evaluate_condition(cond: dict | None, ctx: dict) -> bool:
    """Tiny, safe expression language: {"field","op","value"} plus {"all": [...]}/{"any": [...]}."""
    if not cond:
        return True
    if "all" in cond:
        return all(evaluate_condition(c, ctx) for c in cond["all"])
    if "any" in cond:
        return any(evaluate_condition(c, ctx) for c in cond["any"])
    actual = _get(ctx, cond.get("field", ""))
    op, expected = cond.get("op", "eq"), cond.get("value")
    try:
        if op == "eq":
            return actual == expected
        if op == "ne":
            return actual != expected
        if op == "in":
            return actual in (expected or [])
        if op == "not_in":
            return actual not in (expected or [])
        if op == "truthy":
            return bool(actual)
        if op == "falsy":
            return not actual
        if actual is None:
            return False
        a, e = float(actual), float(expected)
        return {"gt": a > e, "gte": a >= e, "lt": a < e, "lte": a <= e}[op]
    except (TypeError, ValueError, KeyError):
        return False


def check_completeness(requirements: list[dict], ctx: dict, documents: list[DocumentData], today: date | None = None) -> tuple[list[Finding], dict]:
    today = today or date.today()
    findings: list[Finding] = []
    checklist: list[dict] = []
    usable = [d for d in documents if d.processing_ok]

    for req in sorted(requirements, key=lambda r: r.get("sort_order", 100)):
        level = req["level"]
        applies = level != "conditional" or evaluate_condition(req.get("condition"), ctx)
        accepted = set(req["accepted_types"])
        # An identity document marked as the co-applicant's says nothing about the student
        matches = [d for d in usable if d.effective_type in accepted and (d.belongs_to == "student" or d.effective_type not in ID_TYPES)]
        declared_only = [d for d in usable if d.declared_type in accepted and d.effective_type not in accepted]
        entry = {
            "code": req["code"], "name": req["name"], "level": level, "applies": applies,
            "accepted_types": sorted(accepted), "satisfied": False, "document_ids": [d.document_id for d in matches], "issues": [],
        }
        if not applies:
            entry["satisfied"] = None
            checklist.append(entry)
            continue

        is_required = level in ("mandatory", "conditional")
        min_count = int(req.get("min_count") or 1)
        if len(matches) < min_count:
            if is_required:
                expl = f"{req['name']} is required but no matching document was identified."
                if declared_only:
                    expl += f" {len(declared_only)} document(s) were uploaded under this category but the classifier identified them as something else."
                if any(d.effective_type in accepted and d not in matches for d in usable):
                    expl += " A matching document was uploaded, but it is marked as the co-applicant's."
                findings.append(Finding(
                    "completeness", "missing_mandatory_document", f"Missing: {req['name']}", "fail", "high",
                    document_ids=[d.document_id for d in declared_only], explanation=expl,
                    suggested_action=f"Ask the applicant to upload {req['name'].lower()}" + (" or verify the document type manually." if declared_only else "."),
                    requires_manual_review=bool(declared_only), blocks_completeness=not declared_only,
                ))
                entry["issues"].append("missing")
            else:
                findings.append(Finding("completeness", "optional_document_absent", f"Optional: {req['name']} not provided", "pass", "info", explanation=f"{req['name']} is optional."))
            checklist.append(entry)
            continue

        best = max(matches, key=lambda d: (d.manually_verified, d.ocr_confidence))
        satisfied = True
        # readability
        if best.text_length < UNREADABLE_TEXT_CHARS and not best.manually_verified:
            findings.append(Finding(
                "completeness", "document_unreadable", f"Unreadable: {req['name']}", "fail", "high", document_ids=[best.document_id],
                explanation=f"Almost no text could be read from {best.label}.", suggested_action="Request a clearer scan or photo of the document.",
                requires_manual_review=True, blocks_completeness=is_required,
            ))
            entry["issues"].append("unreadable")
            satisfied = False
        elif best.ocr_confidence < LOW_OCR_CONFIDENCE and not best.manually_verified:
            findings.append(Finding(
                "completeness", "document_low_quality", f"Low readability: {req['name']}", "warn", "medium", document_ids=[best.document_id],
                explanation=f"OCR confidence for {best.label} is {best.ocr_confidence:.0%}; extracted values may be unreliable.",
                suggested_action="Verify extracted values against the original document.", requires_manual_review=True,
            ))
            entry["issues"].append("low_quality")

        # mandatory fields
        for field in req.get("required_fields") or []:
            if not best.value(field):
                f = best.fields.get(field)
                low = f is not None and f.status == "low_confidence"
                findings.append(Finding(
                    "completeness", "mandatory_field_missing" if not low else "mandatory_field_low_confidence",
                    f"{req['name']}: '{field.replace('_', ' ')}' {'uncertain' if low else 'not found'}", "warn" if low else "fail", "medium",
                    field_name=field, document_ids=[best.document_id],
                    explanation=f"The field '{field}' could not be {'confidently ' if low else ''}extracted from {best.label}.",
                    suggested_action="Verify the value manually in the document verification screen.", requires_manual_review=True,
                ))
                entry["issues"].append(f"field:{field}")

        # expiry / recency
        exp = best.value("expiry_date")
        if exp:
            d = parse_date(exp) or (date.fromisoformat(exp) if len(exp) == 10 else None)
            if d and d < today:
                findings.append(Finding(
                    "completeness", "document_expired", f"Expired: {req['name']}", "fail", "high", field_name="expiry_date", value_a=exp,
                    source_a=best.label, document_ids=[best.document_id], explanation=f"{best.label} expired on {d.isoformat()}.",
                    suggested_action="Request a valid, unexpired document.", blocks_completeness=is_required,
                ))
                entry["issues"].append("expired")
                satisfied = False
        max_age = req.get("max_age_days")
        if max_age:
            for df in DATE_FIELDS_FOR_RECENCY:
                v = best.value(df)
                if v:
                    try:
                        d = date.fromisoformat(v)
                    except ValueError:
                        d = parse_date(v)
                    if d and (today - d).days > int(max_age):
                        findings.append(Finding(
                            "completeness", "document_outdated", f"Outdated: {req['name']}", "fail", "medium", field_name=df, value_a=v,
                            source_a=best.label, document_ids=[best.document_id],
                            explanation=f"{best.label} is dated {d.isoformat()}, older than the {max_age}-day validity configured for this document.",
                            suggested_action="Request a recently issued document.", requires_manual_review=True,
                        ))
                        entry["issues"].append("outdated")
                    break
            else:
                findings.append(Finding(
                    "completeness", "document_date_missing", f"{req['name']}: date not found", "warn", "medium", document_ids=[best.document_id],
                    explanation=f"No issue date could be read from {best.label}, so its {max_age}-day validity could not be checked.",
                    suggested_action="Read the date on the document and check that it is recent enough.", requires_manual_review=True,
                ))
                entry["issues"].append("undated")

        if satisfied:
            findings.append(Finding("completeness", "document_present", f"Received: {req['name']}", "pass", "info", document_ids=[d.document_id for d in matches]))
        entry["satisfied"] = satisfied
        checklist.append(entry)

    # duplicates and redundant uploads
    seen: dict[str, DocumentData] = {}
    for d in documents:
        if d.sha256 in seen:
            findings.append(Finding(
                "completeness", "duplicate_document", "Duplicate upload", "warn", "low", document_ids=[seen[d.sha256].document_id, d.document_id],
                explanation=f"{d.label} is byte-for-byte identical to {seen[d.sha256].label}.",
                suggested_action="Remove the duplicate or replace it with the intended document.", requires_manual_review=True,
            ))
        else:
            seen[d.sha256] = d

    # unclassified documents
    for d in usable:
        if d.effective_type == "unknown" and not d.manually_verified:
            findings.append(Finding(
                "classification", "unclassified_document", f"Could not identify document type: {d.label}", "unresolved", "medium", document_ids=[d.document_id],
                explanation=f"The classifier could not confidently identify {d.label} (confidence {d.classification_confidence:.0%}).",
                suggested_action="Open the document and confirm its type manually.", requires_manual_review=True,
            ))
        elif d.effective_type != d.declared_type and d.effective_type != "unknown" and not d.manually_verified:
            findings.append(Finding(
                "classification", "declared_type_mismatch", f"Category mismatch: {d.label}", "warn", "medium", document_ids=[d.document_id],
                value_a=d.declared_type, source_a="Category selected by applicant", value_b=d.effective_type, source_b="Automatic classification",
                explanation=f"Uploaded as '{d.declared_type}' but identified as '{d.effective_type}' (confidence {d.classification_confidence:.0%}).",
                suggested_action="Confirm the document type.", requires_manual_review=True,
            ))

    summary = {
        "required_total": sum(1 for c in checklist if c["applies"] and c["level"] in ("mandatory", "conditional")),
        "required_satisfied": sum(1 for c in checklist if c["applies"] and c["level"] in ("mandatory", "conditional") and c["satisfied"]),
        "checklist": checklist,
    }
    return findings, summary
