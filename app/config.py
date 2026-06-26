from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "EndoScan AI"
    api_prefix: str = "/api/v1"
    secret_key: str = "development-only-change-me-64-characters-minimum"
    field_encryption_key: str = ""
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:8000"]
    )
    trusted_hosts: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"]
    )
    database_url: str = f"sqlite:///{(BASE_DIR / 'endoscan_dev.db').as_posix()}"
    redis_url: str = "redis://127.0.0.1:6379/0"
    celery_task_always_eager: bool = True
    storage_backend: str = "local"
    local_storage_path: str = "private_uploads"
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "endoscan-private"
    minio_secure: bool = False
    ceo_username: str = "ceo"
    ceo_password: str = ""
    ceo_email: str = ""
    ceo_api_prefix: str = "/private-ceo"
    ceo_allowed_ips: list[str] = Field(default_factory=list)
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-5-mini"
    openai_organization: str = ""
    openai_project: str = ""
    image_embedding_model: str = "openai/clip-vit-base-patch32"
    ai_timeout_seconds: int = 45
    max_upload_bytes: int = 5 * 1024 * 1024
    cookie_secure: bool = False
    cookie_samesite: str = "strict"
    login_max_failures: int = 5
    login_lock_minutes: int = 15
    session_idle_minutes: int = 30
    prometheus_enabled: bool = True
    sentry_dsn: str = ""
    data_retention_days: int = 1095
    audit_retention_days: int = 1825

    @field_validator(
        "allowed_origins", "trusted_hosts", "ceo_allowed_ips", mode="before"
    )
    @classmethod
    def split_csv(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("ai_provider")
    @classmethod
    def validate_ai_provider(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in {"gemini", "openai"}:
            raise ValueError("AI_PROVIDER must be gemini or openai")
        return normalized

    @property
    def local_storage_dir(self) -> Path:
        path = Path(self.local_storage_path)
        return path if path.is_absolute() else BASE_DIR / path

    @property
    def active_ai_model(self) -> str:
        return self.gemini_model if self.ai_provider == "gemini" else self.openai_model

    def validate_production(self) -> None:
        if self.app_env != "production":
            return
        if len(self.secret_key) < 64 or "change-me" in self.secret_key:
            raise RuntimeError(
                "Production SECRET_KEY must be random and at least 64 characters"
            )
        if not self.database_url.startswith("postgresql"):
            raise RuntimeError("Production requires PostgreSQL")
        if not self.cookie_secure:
            raise RuntimeError("Production cookies require COOKIE_SECURE=true")
        if "*" in self.allowed_origins:
            raise RuntimeError("Wildcard CORS is forbidden in production")
        if not self.ceo_password:
            raise RuntimeError("CEO_PASSWORD is required for first production boot")
        if self.ai_provider == "gemini" and not self.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is required when AI_PROVIDER=gemini")
        if self.ai_provider == "openai" and not self.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when AI_PROVIDER=openai")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_production()
    return settings

