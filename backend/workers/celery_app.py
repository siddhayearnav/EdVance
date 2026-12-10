"""Celery application. Run a worker with:

    celery -A workers.celery_app worker --loglevel=info --concurrency=2 -Q qc

Workers are stateless and can be scaled horizontally (e.g. `docker compose up --scale worker=4`).
"""
from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("edvance", broker=settings.redis_url, backend=settings.redis_url, include=["workers.tasks"])
celery_app.conf.update(
    task_default_queue="qc",
    task_acks_late=True,               # re-deliver if a worker dies mid-job
    worker_prefetch_multiplier=1,      # OCR jobs are heavy; take one at a time
    task_time_limit=15 * 60,
    task_soft_time_limit=12 * 60,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=24 * 3600,
    broker_connection_retry_on_startup=True,
)
