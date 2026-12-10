"""Application configuration loaded from environment variables.

No secrets are hard-coded. In development, values come from a `.env` file
(see `.env.example` at the repository root).
"""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "EDVANCE"
    environment: str = "development"  # development | test | production

    # Database
    database_url: str = "postgresql+psycopg://edvance:edvance@localhost:5432/edvance"

    # Security
    secret_key: str = Field(..., min_length=32, description="JWT signing key. Required, never hard-coded.")
    access_token_expire_minutes: int = 60 * 8
    session_cookie_name: str = "edvance_session"
    cookie_secure: bool = False  # set True behind HTTPS in production
    cors_origins: list[str] = ["http://localhost:3000"]

    # Redis / Celery
    redis_url: str = "redis://localhost:6379/0"
    # celery: queue jobs for worker processes; inline: run the pipeline in-process (tests / no-redis dev)
    qc_execution_mode: str = "celery"

    # Document storage
    storage_backend: str = "local"  # local | s3
    storage_local_root: str = "./storage/private"
    storage_encryption_key: str | None = None  # optional Fernet-compatible key -> encrypt at rest
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    max_upload_mb: int = 10

    # OCR
    ocr_engine: str = "tesseract"  # tesseract | paddle
    tesseract_cmd: str | None = None
    ocr_dpi: int = 200

    # QC thresholds
    classification_min_confidence: float = 0.55
    extraction_min_confidence: float = 0.60

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def storage_root_path(self) -> Path:
        return Path(self.storage_local_root).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
