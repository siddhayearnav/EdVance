"""Dashboard analytics. Every number is computed from the database at request time."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_staff
from app.models import Application, ApplicationStatusHistory, Document, DocumentVerificationResult, ExtractedDocumentData, QualityCheckReport, User, ValidationResult
from app.models.enums import DOCUMENT_TYPE_LABELS

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
def overview(days: int = Query(30, ge=1, le=365), user: User = Depends(require_staff), db: Session = Depends(get_db)):
    submitted = Application.status != "DRAFT"
    by_status = dict(db.execute(select(Application.status, func.count()).where(submitted).group_by(Application.status)).all())
    total = sum(by_status.values())

    current = select(QualityCheckReport).where(QualityCheckReport.is_current.is_(True)).subquery()
    qc_counts = dict(db.execute(select(current.c.status, func.count()).group_by(current.c.status)).all())

    completed = db.execute(select(QualityCheckReport.queued_at, QualityCheckReport.completed_at).where(QualityCheckReport.completed_at.isnot(None))).all()
    durations = [(c - q).total_seconds() for q, c in completed]
    reports_total = len(completed)
    review_runs = db.scalar(select(func.count()).select_from(QualityCheckReport).where(QualityCheckReport.status == "REVIEW", QualityCheckReport.completed_at.isnot(None)))

    awaiting_processing = by_status.get("SUBMITTED", 0) + by_status.get("PROCESSING", 0)
    awaiting_manual = by_status.get("MANUAL_REVIEW", 0)

    since = datetime.now(timezone.utc) - timedelta(days=days)
    day = cast(Application.submitted_at, Date)
    trend_rows = db.execute(select(day, func.count()).where(Application.submitted_at >= since).group_by(day).order_by(day)).all()
    qc_day = cast(QualityCheckReport.completed_at, Date)
    qc_trend = db.execute(select(qc_day, QualityCheckReport.status, func.count()).where(QualityCheckReport.completed_at >= since).group_by(qc_day, QualityCheckReport.status).order_by(qc_day)).all()
    trend: dict[str, dict] = {}
    for d, n in trend_rows:
        trend.setdefault(d.isoformat(), {"date": d.isoformat(), "submitted": 0, "PASS": 0, "REVIEW": 0, "INCOMPLETE": 0})["submitted"] = n
    for d, s, n in qc_trend:
        trend.setdefault(d.isoformat(), {"date": d.isoformat(), "submitted": 0, "PASS": 0, "REVIEW": 0, "INCOMPLETE": 0})[s] = n

    # common document errors: failed/warned checks grouped by code (latest reports only)
    errors = db.execute(
        select(ValidationResult.code, ValidationResult.title, func.count())
        .join(QualityCheckReport, QualityCheckReport.id == ValidationResult.report_id)
        .where(QualityCheckReport.is_current.is_(True), ValidationResult.status.in_(["fail", "warn", "unresolved"]))
        .group_by(ValidationResult.code, ValidationResult.title)
        .order_by(func.count().desc())
        .limit(40)
    ).all()
    grouped: dict[str, dict] = {}
    for code, title, n in errors:
        g = grouped.setdefault(code, {"code": code, "label": code.replace("_", " ").capitalize(), "count": 0, "example": title})
        g["count"] += n
    common_errors = sorted(grouped.values(), key=lambda x: x["count"], reverse=True)[:8]

    doc_types = db.execute(
        select(func.coalesce(Document.verified_type, Document.detected_type, Document.declared_type), func.count()).where(Document.status != "DELETED")
        .group_by(func.coalesce(Document.verified_type, Document.detected_type, Document.declared_type))
    ).all()

    # OCR extraction accuracy: ground truth = fields reviewed by a loan manager.
    # confirmed => machine value was right; corrected => machine value was wrong/missing.
    reviewed = db.execute(
        select(ExtractedDocumentData.field_name, ExtractedDocumentData.status, func.count())
        .where(ExtractedDocumentData.status.in_(["confirmed", "corrected"]))
        .group_by(ExtractedDocumentData.field_name, ExtractedDocumentData.status)
    ).all()
    acc: dict[str, dict] = {}
    for field, status, n in reviewed:
        a = acc.setdefault(field, {"field": field, "confirmed": 0, "corrected": 0})
        a[status] += n
    for a in acc.values():
        a["accuracy"] = round(a["confirmed"] / (a["confirmed"] + a["corrected"]), 3)
    conf_total = sum(a["confirmed"] for a in acc.values())
    corr_total = sum(a["corrected"] for a in acc.values())

    classification_reviews = db.scalar(select(func.count()).select_from(DocumentVerificationResult).where(DocumentVerificationResult.action == "confirm_type"))

    return {
        "total_applications": total,
        "by_status": by_status,
        "awaiting_processing": awaiting_processing,
        "awaiting_manual_verification": awaiting_manual,
        "qc": {"PASS": qc_counts.get("PASS", 0), "REVIEW": qc_counts.get("REVIEW", 0), "INCOMPLETE": qc_counts.get("INCOMPLETE", 0), "PROCESSING": qc_counts.get("PROCESSING", 0)},
        "avg_qc_processing_seconds": round(sum(durations) / len(durations), 2) if durations else None,
        "manual_review_rate": round(review_runs / reports_total, 3) if reports_total else None,
        "qc_runs_total": reports_total,
        "trend": sorted(trend.values(), key=lambda x: x["date"]),
        "common_errors": common_errors,
        "document_types": [{"type": t, "label": DOCUMENT_TYPE_LABELS.get(t, t), "count": n} for t, n in sorted(doc_types, key=lambda x: -x[1])],
        "ocr_accuracy": {
            "available": (conf_total + corr_total) > 0,
            "reviewed_fields": conf_total + corr_total,
            "overall": round(conf_total / (conf_total + corr_total), 3) if (conf_total + corr_total) else None,
            "by_field": sorted(acc.values(), key=lambda x: x["field"]),
            "method": "Ground truth = extracted fields that loan managers confirmed or corrected during verification.",
        },
        "classification_overrides": classification_reviews,
        "decisions": {"SANCTIONED": by_status.get("SANCTIONED", 0), "REJECTED": by_status.get("REJECTED", 0)},
    }


@router.get("/status-timeline")
def status_timeline(user: User = Depends(require_staff), db: Session = Depends(get_db)):
    rows = db.execute(select(ApplicationStatusHistory.to_status, func.count()).group_by(ApplicationStatusHistory.to_status)).all()
    return {s: n for s, n in rows}
