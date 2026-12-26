from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
# Hosted databases usually sit behind a transaction-mode pooler, where server-side prepared statements can break
CONNECT_ARGS = {"prepare_threshold": None} if _settings.serverless else {}
engine = create_engine(_settings.database_url, pool_pre_ping=True, future=True, connect_args=CONNECT_ARGS)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
