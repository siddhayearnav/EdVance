"""Bring the database up to date before the API starts, on hosts without a separate release step.

    python -m app.release

Safe to run from several instances at once and on every start: it does nothing once the schema is
current and the reference data is loaded.
"""
import logging
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import select, text

from app.core.database import SessionLocal, engine
from app.models import Role
from app.seed import seed

log = logging.getLogger("edvance.release")
LOCK_KEY = 7_261_002  # pg advisory lock id; see ASSIGNMENT_LOCK_KEY for the other one in use
BACKEND = Path(__file__).resolve().parent.parent


def release() -> None:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()
    # The lock is held by this open transaction, while the migrations use a connection of their own
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_KEY})
        current = MigrationContext.configure(conn).get_current_revision()
        if current != head:
            log.info("Migrating the database from %s to %s", current, head)
            command.upgrade(config, "head")
        with SessionLocal() as db:
            if db.scalar(select(Role.id).limit(1)) is None:
                # Never let the seed invent passwords here: it would print them to the host's logs
                missing = [n for n in ("SEED_ADMIN_PASSWORD", "SEED_MANAGER_PASSWORD") if not os.environ.get(n)]
                if missing:
                    sys.exit("Set " + " and ".join(missing) + " so the staff accounts can be created")
                log.info("Loading reference data and staff accounts")
                seed(db)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    release()
