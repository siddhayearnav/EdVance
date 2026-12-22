"""Delivers the email outbox: from a background thread, or during requests on a serverless host."""
import asyncio
import logging
import threading
from contextlib import asynccontextmanager

from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.mail.service import deliver_pending

logger = logging.getLogger("edvance.mail")


def _run(stop: threading.Event, interval: float) -> None:
    while not stop.wait(interval):
        try:
            deliver_pending()
        except Exception:  # e.g. the database is restarting; try again on the next tick
            logger.exception("Could not process the email outbox")


def delivers_in_request() -> bool:
    settings = get_settings()
    return settings.serverless and settings.email_backend != "off"


async def deliver_before_responding() -> None:
    """Send what is due while the request is still open. A failure stays in the outbox for a later request."""
    try:
        await run_in_threadpool(deliver_pending, 5)
    except Exception:
        logger.exception("Could not process the email outbox")


async def run_with_fixed_duration(func, *args, seconds: float) -> None:
    """Run `func`, then the outbox, taking `seconds` whatever they do, so timing reveals nothing about the result."""

    async def work():
        try:
            await run_in_threadpool(func, *args)
        except Exception:
            logger.exception("%s failed", getattr(func, "__name__", func))
        await deliver_before_responding()

    task = asyncio.create_task(work())
    _running.add(task)  # keep a reference: work that overruns continues while the instance is awake
    task.add_done_callback(_running.discard)
    await asyncio.sleep(seconds)


_running: set[asyncio.Task] = set()


@asynccontextmanager
async def email_sender(_app):
    settings = get_settings()
    stop = threading.Event()
    if settings.email_backend != "off" and settings.email_poll_seconds > 0 and not settings.serverless:
        threading.Thread(target=_run, args=(stop, settings.email_poll_seconds), name="email-sender", daemon=True).start()
    yield
    stop.set()
