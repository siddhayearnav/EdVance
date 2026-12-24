"""Application configuration loaded from environment variables.

No secrets are hard-coded. In development, values come from a `.env` file
(see `.env.example` at the repository root).
"""
import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore",
                                      hide_input_in_errors=True)  # a bad setting must not print the others, secrets included, to the log

    app_name: str = "EDVANCE"
    environment: str = "development"  # development | test | production

    # Database
    database_url: str = Field("postgresql+psycopg://edvance:edvance@localhost:5432/edvance", repr=False)

    # Security
    secret_key: str = Field(..., min_length=32, repr=False, description="JWT signing key. Required, never hard-coded.")
    access_token_expire_minutes: int = 60 * 8
    session_cookie_name: str = "edvance_session"
    cookie_secure: bool = False  # set True behind HTTPS in production
    # Accepts a JSON list ('["https://a.com"]') or a comma-separated string ("https://a.com,https://b.com")
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # Brute-force protection: failed sign-ins allowed per window, per email and per client IP
    login_max_failures_per_email: int = 5
    login_max_failures_per_ip: int = 20
    login_failure_window_minutes: int = 15
    register_max_per_ip: int = 30  # accounts one client IP may create per window

    # Self-service password reset
    password_reset_expire_minutes: int = 60
    password_reset_max_per_email: int = 3  # requests allowed per login_failure_window_minutes
    password_reset_max_per_ip: int = 20

    # Email. console: write messages to the API log (no provider needed); smtp: send them; off: in-app only
    email_backend: Literal["console", "smtp", "off"] = "console"
    email_from: str = ""  # e.g. EDVANCE <no-reply@your-domain>
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_username: str = ""
    smtp_password: str = Field("", repr=False)
    email_poll_seconds: float = 3  # how often the API checks for email to send; 0 disables sending
    app_base_url: str = "http://localhost:3000"  # public address of the web app, used for links in email

    # Redis / Celery
    redis_url: str = "redis://localhost:6379/0"
    # celery: queue jobs for worker processes; inline: run the pipeline in-process (tests / no-redis dev)
    qc_execution_mode: str = "celery"
    # A run still PROCESSING after this long is treated as dead (must exceed the Celery hard time limit of 15 min)
    qc_stale_after_minutes: int = 30

    # Document storage
    storage_backend: str = "local"  # local | s3
    storage_local_root: str = "./storage/private"
    storage_encryption_key: str | None = Field(None, repr=False)  # Fernet key: encrypts uploads at rest. Required in production
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = Field(None, repr=False)
    max_upload_mb: int = 10

    # OCR
    ocr_engine: str = "tesseract"  # tesseract | paddle
    tesseract_cmd: str | None = None
    ocr_languages: str = "eng+hin"  # Tesseract packs, joined with +. English first: the Hindi pack misreads digits
    ocr_dpi: int = 200

    # QC thresholds
    classification_min_confidence: float = 0.55
    extraction_min_confidence: float = 0.60

    @field_validator("storage_encryption_key")
    @classmethod
    def usable_encryption_key(cls, v: str | None) -> str | None:
        if v:
            try:
                Fernet(v)
            except ValueError:
                raise ValueError("STORAGE_ENCRYPTION_KEY is not a Fernet key (see .env.example for how to make one)") from None
        return v or None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("app_base_url")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @model_validator(mode="after")
    def smtp_is_complete(self):
        missing = [name for name, value in (("SMTP_HOST", self.smtp_host), ("EMAIL_FROM", self.email_from)) if not value]
        if self.email_backend == "smtp" and missing:
            raise ValueError("EMAIL_BACKEND=smtp also needs " + " and ".join(missing))
        return self

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @model_validator(mode="after")
    def production_safety(self):
        """Refuse to start a production deployment with development-only settings."""
        if not self.is_production:
            return self
        problems = []
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true (serve over HTTPS)")
        if self.qc_execution_mode != "celery":
            problems.append("QC_EXECUTION_MODE must be 'celery' (inline mode is for development only)")
        if "change-me" in self.secret_key:
            problems.append("SECRET_KEY still has the example value")
        if any(o.startswith("http://") and "localhost" not in o and "127.0.0.1" not in o for o in self.cors_origins) or "*" in self.cors_origins:
            problems.append("CORS_ORIGINS must list explicit https:// origins")
        if not self.storage_encryption_key:
            problems.append("STORAGE_ENCRYPTION_KEY must be set (applicants' documents are encrypted with it)")
        if self.email_backend == "smtp" and self.smtp_security == "none" and self.smtp_password:
            problems.append("SMTP_SECURITY must be 'starttls' or 'ssl' (the mail password would be sent unencrypted)")
        if self.email_backend == "console":
            problems.append("EMAIL_BACKEND must be 'smtp' or 'off' (console writes password reset links to the logs)")
        if not self.app_base_url.startswith("https://"):
            problems.append("APP_BASE_URL must be the https:// address of the web app")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self

    @property
    def storage_root_path(self) -> Path:
        return Path(self.storage_local_root).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
