"""Settings come from environment variables only. Nothing secret has a usable default."""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    # Role that owns the tables. Used by migrations only; the app connects with database_url.
    migration_database_url: str | None = None
    # Fernet key. Encrypts resumes, offer letters and provider credentials at rest.
    encryption_key: str

    app_url: str = "http://localhost:8080"
    cookie_secure: bool = False
    storage_dir: Path = Path("storage")
    static_dir: Path | None = None
    session_days: int = 14
    allow_registration: bool = True
    admin_email: str | None = None
    max_upload_mb: int = 5
    trust_proxy_headers: bool = False

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def _psycopg(cls, v: str | None) -> str | None:
        # Cloud hosts hand out postgres:// URLs; SQLAlchemy needs the driver name.
        if v:
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix):]
        return v or None

    @field_validator("admin_email", mode="before")
    @classmethod
    def _blank(cls, v):
        return v.strip().lower() if v and v.strip() else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
