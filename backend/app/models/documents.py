import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, enum_check, utcnow, uuid_pk
from app.models.enums import DocumentStatus, DocumentType, ExtractionStatus


class Document(TimestampMixin, Base):
    """A logical document slot on an application. Physical files live in DocumentVersion rows."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(enum_check("status", [s.value for s in DocumentStatus]), name="ck_document_status"),
        CheckConstraint(enum_check("declared_type", [t.value for t in DocumentType]), name="ck_document_declared_type"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    declared_type: Mapped[str] = mapped_column(String(32), nullable=False)  # what the student said it is
    detected_type: Mapped[str | None] = mapped_column(String(32))  # what the classifier thinks
    classification_confidence: Mapped[float | None] = mapped_column(Float)
    verified_type: Mapped[str | None] = mapped_column(String(32))  # set by a manager when confirming
    belongs_to: Mapped[str] = mapped_column(String(16), default="student", nullable=False)  # student | co_applicant
    status: Mapped[str] = mapped_column(String(32), default=DocumentStatus.UPLOADED.value, nullable=False)
    current_version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    application: Mapped["Application"] = relationship(back_populates="documents")
    versions: Mapped[list["DocumentVersion"]] = relationship(back_populates="document", cascade="all, delete-orphan", order_by="DocumentVersion.version_no")

    @property
    def effective_type(self) -> str:
        return self.verified_type or self.detected_type or DocumentType.UNKNOWN.value

    @property
    def current_version(self) -> "DocumentVersion | None":
        for v in self.versions:
            if v.version_no == self.current_version_no:
                return v
        return None


class DocumentVersion(Base):
    """Immutable record of one uploaded file. Replacements create a new version; old ones are kept."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_no", name="uq_document_version"),
        Index("ix_document_versions_sha256", "sha256"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    file_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    encrypted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    replacement_reason: Mapped[str | None] = mapped_column(Text)

    # Processing outputs
    processing_status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)  # pending|processing|done|failed
    processing_error: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ocr_engine: Mapped[str | None] = mapped_column(String(32))
    ocr_text: Mapped[str | None] = mapped_column(Text)
    ocr_pages: Mapped[list | None] = mapped_column(JSONB)  # [{page, text, confidence, method}]
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    classification: Mapped[dict | None] = mapped_column(JSONB)  # {type, confidence, scores, evidence}

    document: Mapped[Document] = relationship(back_populates="versions")
    extracted_fields: Mapped[list["ExtractedDocumentData"]] = relationship(back_populates="document_version", cascade="all, delete-orphan")


class ExtractedDocumentData(TimestampMixin, Base):
    __tablename__ = "extracted_document_data"
    __table_args__ = (
        CheckConstraint(enum_check("status", [s.value for s in ExtractionStatus]), name="ck_extracted_status"),
        UniqueConstraint("document_version_id", "field_name", name="uq_extracted_field"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"), index=True, nullable=False)
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    source_page: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence: Mapped[str | None] = mapped_column(Text)  # the OCR snippet the value came from
    original_value: Mapped[str | None] = mapped_column(Text)  # machine value before any human correction

    document_version: Mapped[DocumentVersion] = relationship(back_populates="extracted_fields")


class DocumentVerificationResult(Base):
    """Immutable audit trail of every human verification action on a document or field."""

    __tablename__ = "document_verification_results"
    __table_args__ = (
        CheckConstraint(
            "action IN ('confirm_field','correct_field','flag_discrepancy','request_replacement','verify_document','reject_document','confirm_type')",
            name="ck_verification_action",
        ),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False)
    document_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_versions.id", ondelete="SET NULL"))
    extracted_field_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("extracted_document_data.id", ondelete="SET NULL"))
    field_name: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_value: Mapped[str | None] = mapped_column(Text)
    corrected_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    reviewer: Mapped["User"] = relationship()


from app.models.applications import Application  # noqa: E402,F401
from app.models.users import User  # noqa: E402,F401
