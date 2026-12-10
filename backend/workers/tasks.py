from celery.exceptions import SoftTimeLimitExceeded

from app.quality_check.service import _fail_report, run_quality_check
from workers.celery_app import celery_app


@celery_app.task(name="edvance.run_quality_check", bind=True)
def run_quality_check_task(self, report_id: str, force_document_ids: list[str] | None = None) -> str:
    try:
        return run_quality_check(report_id, force_document_ids=force_document_ids)
    except SoftTimeLimitExceeded:
        _fail_report(report_id, "Processing exceeded the time limit")
        return "REVIEW"
