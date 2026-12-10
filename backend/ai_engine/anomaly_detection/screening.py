"""Stage 6 - anomaly screening.

Heuristic indicators that a document deserves a closer human look. They are explicitly *not* fraud
findings: every flag is phrased as an indicator and routes the application to manual verification.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from ai_engine.types import AnomalyFlag, DocumentData

EDITING_SOFTWARE = re.compile(r"photoshop|gimp|canva|picsart|snapseed|pixelmator|affinity|paint\.net|illustrator|inkscape|pdf\s*editor|sejda|ilovepdf|smallpdf|pdfescape|phantompdf|nitro", re.I)
PAGE_OF = re.compile(r"page\s*(\d{1,2})\s*(?:of|/)\s*(\d{1,2})", re.I)
DATE_FIELDS = ("letter_date", "certificate_date", "issue_date", "start_date")
MIN_TEXT_BY_TYPE = {"marksheet": 150, "transcript": 150, "admission_letter": 150, "fee_structure": 80, "income_certificate": 80, "bank_statement": 150}


def screen_document(d: DocumentData, full_text: str, today: date | None = None) -> list[AnomalyFlag]:
    today = today or date.today()
    flags: list[AnomalyFlag] = []
    md = d.metadata or {}

    software = " ".join(str(x) for x in [md.get("producer"), md.get("creator"), (md.get("exif") or {}).get("Software")] if x)
    if software and EDITING_SOFTWARE.search(software):
        flags.append(AnomalyFlag(
            "editing_software_metadata", "medium",
            f"File metadata indicates it was produced or saved with image/PDF editing software ({software[:80]}). Official documents are usually issued by the institution's own systems.",
            d.document_id, {"software": software[:200]},
        ))

    if md.get("format") == "pdf":
        created, modified = md.get("created"), md.get("modified")
        if created and modified:
            try:
                c, m = datetime.fromisoformat(created), datetime.fromisoformat(modified)
                if (m - c).days >= 2:
                    flags.append(AnomalyFlag("modified_after_creation", "low", f"The PDF was modified {(m - c).days} days after it was created.", d.document_id, {"created": created, "modified": modified}))
            except ValueError:
                pass
        if (md.get("incremental_updates") or 1) > 2:
            flags.append(AnomalyFlag("multiple_revisions", "low", f"The PDF contains {md['incremental_updates']} saved revisions, which can indicate later edits.", d.document_id, {"revisions": md["incremental_updates"]}))

    for m in PAGE_OF.finditer(full_text or ""):
        total = int(m.group(2))
        if 1 < total <= 50 and total > d.page_count:
            flags.append(AnomalyFlag("missing_pages", "medium", f"The document refers to {total} pages but only {d.page_count} page(s) were uploaded.", d.document_id, {"declared_pages": total, "uploaded_pages": d.page_count}))
            break

    for field in DATE_FIELDS:
        v = d.value(field)
        if v and field != "start_date":
            try:
                dt = date.fromisoformat(v)
            except ValueError:
                continue
            if dt > today:
                flags.append(AnomalyFlag("future_dated", "medium", f"The document's {field.replace('_', ' ')} ({v}) is in the future.", d.document_id, {"field": field, "value": v}))

    min_text = MIN_TEXT_BY_TYPE.get(d.effective_type)
    if min_text and 0 < d.text_length < min_text:
        flags.append(AnomalyFlag("unusual_formatting", "low", f"Much less text than usual was found for a {d.effective_type.replace('_', ' ')} ({d.text_length} characters).", d.document_id, {"text_length": d.text_length}))

    if md.get("format") in ("jpeg", "png", "jpg") and d.ocr_confidence and d.ocr_confidence < 0.5:
        flags.append(AnomalyFlag("poor_image_quality", "low", f"Image quality is poor (OCR confidence {d.ocr_confidence:.0%}); text may have been altered or is hard to read.", d.document_id, {"ocr_confidence": d.ocr_confidence}))
    return flags


def screen_application(documents: list[DocumentData], texts: dict[str, str], external_duplicates: dict[str, list[str]] | None = None, today: date | None = None) -> list[AnomalyFlag]:
    flags: list[AnomalyFlag] = []
    for d in documents:
        flags.extend(screen_document(d, texts.get(d.document_id, ""), today))
    seen: dict[str, DocumentData] = {}
    for d in documents:
        if d.sha256 in seen:
            flags.append(AnomalyFlag("duplicate_file", "medium", f"{d.label} is an identical copy of {seen[d.sha256].label}.", d.document_id, {"duplicate_of": seen[d.sha256].document_id}))
        seen.setdefault(d.sha256, d)
    for doc_id, refs in (external_duplicates or {}).items():
        if refs:
            flags.append(AnomalyFlag(
                "duplicate_across_applications", "high",
                f"The identical file was also submitted with {len(refs)} other application(s) ({', '.join(refs[:3])}). This may be legitimate (e.g. siblings) but needs verification.",
                doc_id, {"other_applications": refs[:10]},
            ))
    return flags
