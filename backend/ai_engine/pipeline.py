"""QC pipeline orchestration (pure functions; persistence lives in app.quality_check.service).

Safety rules enforced here:
  * An AI/OCR failure or any incomplete stage can never produce PASS.
  * PASS requires every stage to have completed, every applicable mandatory requirement to be
    satisfied, and no finding/flag requiring human verification.
  * PASS is a quality-check outcome only. It is not loan approval.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ai_engine.anomaly_detection.screening import screen_application
from ai_engine.classification.classifier import classify
from ai_engine.completeness.checker import check_completeness
from ai_engine.confidence_scoring.scoring import document_confidence, overall_confidence
from ai_engine.cross_validation.validator import Tolerances, cross_validate
from ai_engine.extraction.extractors import extract_fields
from ai_engine.normalize import mask_aadhaar, mask_labelled_aadhaar
from ai_engine.ocr.service import run_ocr
from ai_engine.types import AnomalyFlag, Classification, DocumentData, ExtractedField, Finding, OCRResult

STAGES = ["ingestion", "ocr", "classification", "extraction", "completeness", "cross_validation", "anomaly_screening", "report"]
REVIEW_SEVERITIES = {"medium", "high", "critical"}
MIN_OVERALL_CONFIDENCE = 0.6


@dataclass
class DocumentProcessingResult:
    ocr: OCRResult
    classification: Classification
    fields: dict[str, ExtractedField]


def process_document(data: bytes, mime_type: str, *, ocr_engine: str = "tesseract", dpi: int = 200, tesseract_cmd: str | None = None, ocr_languages: str = "eng+hin",
                     classification_min_confidence: float = 0.55, extraction_min_confidence: float = 0.6, forced_type: str | None = None) -> DocumentProcessingResult:
    """OCR -> classification -> extraction for one file. Raises on engine failure (caller records it)."""
    ocr = run_ocr(data, mime_type, engine_name=ocr_engine, dpi=dpi, tesseract_cmd=tesseract_cmd, languages=ocr_languages)
    cls = classify(ocr.full_text, classification_min_confidence)
    doc_type = forced_type or cls.doc_type
    fields = extract_fields(doc_type, ocr.pages, extraction_min_confidence) if doc_type != "unknown" else {}
    mask = mask_aadhaar if "aadhaar" in (doc_type, cls.doc_type) else mask_labelled_aadhaar
    for page in ocr.pages:
        page.text = mask(page.text)
    cls.evidence = [mask(e) for e in cls.evidence]
    for f in fields.values():
        f.value, f.evidence = f.value and mask(f.value), f.evidence and mask(f.evidence)
    return DocumentProcessingResult(ocr, cls, fields)


@dataclass
class QCOutcome:
    status: str
    pipeline_complete: bool
    reasons: list[str]
    findings: list[Finding]
    flags: list[AnomalyFlag]
    stage_status: dict[str, str]
    summary: dict = field(default_factory=dict)
    overall_confidence: float | None = None


def decide_status(*, pipeline_complete: bool, findings: list[Finding], flags: list[AnomalyFlag], documents: list[DocumentData], confidence: float | None, completeness_summary: dict) -> tuple[str, list[str]]:
    reasons: list[str] = []
    if not pipeline_complete:
        reasons.append("Processing did not complete for every document or stage; manual review required.")
        return "REVIEW", reasons
    blocking = [f for f in findings if f.blocks_completeness]
    if blocking:
        reasons += [f.title for f in blocking]
        return "INCOMPLETE", reasons
    review = [f for f in findings if f.requires_manual_review or (f.status in ("fail", "unresolved") and f.severity in REVIEW_SEVERITIES)]
    reasons += [f.title for f in review]
    if flags:
        reasons += [f"Anomaly indicator: {f.flag_type.replace('_', ' ')}" for f in flags]
    if confidence is not None and confidence < MIN_OVERALL_CONFIDENCE:
        reasons.append(f"Overall extraction confidence is low ({confidence:.0%}).")
    if completeness_summary.get("required_total", 0) == 0:
        reasons.append("No document requirements are configured; automatic PASS is not possible.")
    if not documents:
        reasons.append("No documents were processed.")
    if reasons:
        return "REVIEW", reasons
    # Explicit PASS preconditions (belt and braces)
    if not (pipeline_complete and completeness_summary["required_satisfied"] == completeness_summary["required_total"]):
        return "REVIEW", ["Mandatory requirements could not be confirmed as satisfied."]
    return "PASS", ["All applicable mandatory checks completed successfully."]


def assess_application(*, form: dict, context: dict, requirements: list[dict], documents: list[DocumentData], texts: dict[str, str],
                       stage_status: dict[str, str], external_duplicates: dict[str, list[str]] | None = None, tolerances: dict | None = None,
                       today: date | None = None) -> QCOutcome:
    stage_status = dict(stage_status)
    findings: list[Finding] = []
    flags: list[AnomalyFlag] = []
    completeness_summary: dict = {"required_total": 0, "required_satisfied": 0, "checklist": []}

    for d in documents:
        if not d.processing_ok:
            findings.append(Finding("pipeline", "document_processing_failed", f"Processing failed: {d.label}", "unresolved", "high", document_ids=[d.document_id],
                                    explanation="OCR/classification could not be completed for this document.", suggested_action="Reprocess the document or verify it manually.",
                                    requires_manual_review=True))
        else:
            for f in d.fields.values():
                if f.status == "low_confidence":
                    findings.append(Finding("extraction", "low_confidence_field", f"Low-confidence value: {f.field_name.replace('_', ' ')} ({d.label})", "warn", "low",
                                            field_name=f.field_name, value_a=f.value, source_a=d.label, document_ids=[d.document_id],
                                            explanation=f"Extracted with confidence {f.confidence:.0%}.", suggested_action="Confirm or correct the value."))

    try:
        cf, completeness_summary = check_completeness(requirements, context, documents, today)
        findings += cf
        stage_status["completeness"] = "ok"
    except Exception as exc:  # never let a bug turn into PASS
        stage_status["completeness"] = "failed"
        findings.append(Finding("pipeline", "stage_failed", "Completeness check failed", "unresolved", "high", explanation=str(exc), requires_manual_review=True))

    try:
        findings += cross_validate(form, documents, Tolerances.from_config(tolerances))
        stage_status["cross_validation"] = "ok"
    except Exception as exc:
        stage_status["cross_validation"] = "failed"
        findings.append(Finding("pipeline", "stage_failed", "Cross-document validation failed", "unresolved", "high", explanation=str(exc), requires_manual_review=True))

    try:
        flags = screen_application(documents, texts, external_duplicates, today)
        stage_status["anomaly_screening"] = "ok"
    except Exception as exc:
        stage_status["anomaly_screening"] = "failed"
        findings.append(Finding("pipeline", "stage_failed", "Anomaly screening failed", "unresolved", "high", explanation=str(exc), requires_manual_review=True))

    confidence = overall_confidence([d for d in documents if d.processing_ok])
    pipeline_complete = all(stage_status.get(s) == "ok" for s in STAGES if s != "report") and all(d.processing_ok for d in documents)
    status, reasons = decide_status(pipeline_complete=pipeline_complete, findings=findings, flags=flags, documents=documents, confidence=confidence, completeness_summary=completeness_summary)
    stage_status["report"] = "ok"

    discrepancies = [f for f in findings if f.category == "cross_validation" and f.status != "pass"]
    summary = {
        "documents_received": [{"document_id": d.document_id, "label": d.label, "type": d.effective_type, "declared_type": d.declared_type,
                                "classification_confidence": d.classification_confidence, "confidence": document_confidence(d), "processing_ok": d.processing_ok} for d in documents],
        "documents_missing": [c["name"] for c in completeness_summary.get("checklist", []) if c.get("applies") and c["level"] != "optional" and "missing" in c.get("issues", [])],
        "checklist": completeness_summary.get("checklist", []),
        "counts": {
            "checks_total": len(findings), "passed": sum(1 for f in findings if f.status == "pass"),
            "failed": sum(1 for f in findings if f.status == "fail"), "warnings": sum(1 for f in findings if f.status == "warn"),
            "unresolved": sum(1 for f in findings if f.status == "unresolved"), "discrepancies": len(discrepancies), "anomaly_flags": len(flags),
            "manual_review_items": sum(1 for f in findings if f.requires_manual_review) + len(flags),
        },
        "disclaimer": "A quality-check PASS confirms document completeness and consistency only. It is not a loan approval.",
    }
    return QCOutcome(status, pipeline_complete, reasons, findings, flags, stage_status, summary, confidence)
