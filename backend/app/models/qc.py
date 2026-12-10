import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import enum_check, utcnow, uuid_pk
from app.models.enums import CheckStatus, QCStatus, Severity


class QualityCheckReport(Base):
    __tablename__ = "quality_check_reports"
    __table_args__ = (
        CheckConstraint(enum_check("status", [s.value for s in QCStatus]), name="ck_qc_status"),
        # Defence in depth: a PASS can only be stored for a fully completed pipeline.
        CheckConstraint("status <> 'PASS' OR pipeline_complete = true", name="ck_qc_pass_requires_complete_pipeline"),
        Index("ix_qc_reports_app_run", "application_id", "run_number"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=QCStatus.PROCESSING.value, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pipeline_complete: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stage_status: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)  # {stage: ok|failed|skipped}
    summary: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    overall_confidence: Mapped[float | None] = mapped_column(Float)
    status_reasons: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    trigger_reason: Mapped[str | None] = mapped_column(String(64))
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    # manual resolution of a REVIEW report
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note: Mapped[str | None] = mapped_column(Text)

    results: Mapped[list["ValidationResult"]] = relationship(back_populates="report", cascade="all, delete-orphan", order_by="ValidationResult.created_at")
    risk_flags: Mapped[list["RiskFlag"]] = relationship(back_populates="report", cascade="all, delete-orphan")


class ValidationResult(Base):
    """One check outcome inside a QC report (completeness, cross-document, extraction, classification)."""

    __tablename__ = "validation_results"
    __table_args__ = (
        CheckConstraint(enum_check("status", [s.value for s in CheckStatus]), name="ck_vr_status"),
        CheckConstraint(enum_check("severity", [s.value for s in Severity]), name="ck_vr_severity"),
        CheckConstraint(
            "category IN ('ingestion','classification','extraction','completeness','cross_validation','anomaly','pipeline')",
            name="ck_vr_category",
        ),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quality_check_reports.id", ondelete="CASCADE"), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(64))
    value_a: Mapped[str | None] = mapped_column(Text)
    source_a: Mapped[str | None] = mapped_column(String(255))
    value_b: Mapped[str | None] = mapped_column(Text)
    source_b: Mapped[str | None] = mapped_column(String(255))
    document_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    suggested_action: Mapped[str | None] = mapped_column(Text)
    similarity: Mapped[float | None] = mapped_column(Float)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Manual resolution
    resolution: Mapped[str | None] = mapped_column(String(16))  # confirmed | overridden
    resolution_reason: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    report: Mapped[QualityCheckReport] = relationship(back_populates="results")


class RiskFlag(Base):
    """Anomaly indicators. These are prompts for human verification, never findings of fraud."""

    __tablename__ = "risk_flags"
    __table_args__ = (
        CheckConstraint(enum_check("severity", [s.value for s in Severity]), name="ck_risk_severity"),
        CheckConstraint("status IN ('open','dismissed','confirmed')", name="ck_risk_status"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quality_check_reports.id", ondelete="CASCADE"), index=True, nullable=False)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    flag_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    review_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    report: Mapped[QualityCheckReport] = relationship(back_populates="risk_flags")


class EligibilityAssessment(Base):
    __tablename__ = "eligibility_assessments"
    __table_args__ = (CheckConstraint("outcome IN ('MEETS_CRITERIA','DOES_NOT_MEET','UNRESOLVED')", name="ck_eligibility_outcome"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False)
    run_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    rule_results: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    passed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unresolved_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recommended_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
