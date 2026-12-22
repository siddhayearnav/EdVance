"""Background thread that delivers the email outbox while the API is running."""
import logging
import threading
from contextlib import asynccontextmanager

from app.core.config import get_settings
from app.mail.service import deliver_pending

logger = logging.getLogger("edvance.mail")


def _run(stop: threading.Event, interval: float) -> None:
    while not stop.wait(interval):
        try:
            deliver_pending()
        except Exception:  # e.g. the database is restarting; try again on the next tick
            logger.exception("Could not process the email outbox")


@asynccontextmanager
async def email_sender(_app):
    settings = get_settings()
    stop = threading.Event()
    if settings.email_backend != "off" and settings.email_poll_seconds > 0:
        threading.Thread(target=_run, args=(stop, settings.email_poll_seconds), name="email-sender", daemon=True).start()
    yield
    stop.set()
