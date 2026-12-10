"""Confidence aggregation for documents and the overall QC report."""
from __future__ import annotations

from ai_engine.extraction.extractors import EXTRACTION_SCHEMA
from ai_engine.types import DocumentData


def document_confidence(d: DocumentData) -> float:
    """Classification confidence x mean confidence of the key fields expected for the type."""
    if not d.processing_ok:
        return 0.0
    if d.manually_verified:
        return 1.0
    keys = EXTRACTION_SCHEMA.get(d.effective_type, [])
    if keys:
        field_conf = sum(d.fields[k].confidence if k in d.fields else 0.0 for k in keys) / len(keys)
    else:
        field_conf = d.ocr_confidence
    return round(d.classification_confidence * 0.4 + field_conf * 0.6, 3)


def overall_confidence(documents: list[DocumentData]) -> float | None:
    if not documents:
        return None
    return round(sum(document_confidence(d) for d in documents) / len(documents), 3)
