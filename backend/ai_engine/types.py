"""Data structures shared by the AI engine stages.

The engine is deliberately free of database code: it takes plain data in and returns plain
data out, which keeps every stage unit-testable and lets workers scale independently.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class PageText:
    page: int
    text: str
    confidence: float  # 0..1
    method: str  # pdf_text_layer | tesseract | paddle
    word_count: int = 0


@dataclass
class OCRResult:
    engine: str
    pages: list[PageText]

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages)

    @property
    def mean_confidence(self) -> float:
        weighted = [(p.confidence, max(p.word_count, 1)) for p in self.pages if p.text.strip()]
        if not weighted:
            return 0.0
        return round(sum(c * w for c, w in weighted) / sum(w for _, w in weighted), 4)

    def to_json(self) -> list[dict]:
        return [asdict(p) for p in self.pages]


@dataclass
class Classification:
    doc_type: str
    confidence: float
    scores: dict[str, float]
    evidence: list[str]
    confident: bool

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class ExtractedField:
    field_name: str
    value: str | None
    normalized_value: str | None
    confidence: float
    source_page: int | None
    status: str  # extracted | low_confidence | not_found
    evidence: str | None = None

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class DocumentData:
    """A processed document as seen by the application-level QC stages."""

    document_id: str
    label: str  # human readable, e.g. "Admission letter (offer.pdf)"
    declared_type: str
    effective_type: str
    classification_confidence: float
    belongs_to: str  # student | co_applicant
    sha256: str
    page_count: int
    processing_ok: bool
    ocr_confidence: float
    text_length: int
    fields: dict[str, ExtractedField] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    uploaded_at: str | None = None
    manually_verified: bool = False

    def value(self, name: str) -> str | None:
        f = self.fields.get(name)
        if f and f.status != "not_found" and f.value not in (None, ""):
            return f.normalized_value or f.value
        return None


@dataclass
class Finding:
    """A single QC check outcome."""

    category: str  # ingestion | classification | extraction | completeness | cross_validation | anomaly | pipeline
    code: str
    title: str
    status: str  # pass | fail | warn | unresolved
    severity: str  # info | low | medium | high | critical
    field_name: str | None = None
    value_a: str | None = None
    source_a: str | None = None
    value_b: str | None = None
    source_b: str | None = None
    document_ids: list[str] = field(default_factory=list)
    explanation: str | None = None
    suggested_action: str | None = None
    similarity: float | None = None
    requires_manual_review: bool = False
    blocks_completeness: bool = False  # mandatory info missing -> INCOMPLETE

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class AnomalyFlag:
    flag_type: str
    severity: str
    description: str
    document_id: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
