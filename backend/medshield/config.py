"""Runtime configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv

# Prefer the shared repository-level configuration, retaining legacy fallbacks.
_base_dir = Path(__file__).resolve().parents[1]
for _candidate in (
    _base_dir.parent / ".env.local",
    _base_dir.parent / ".env",
    _base_dir / ".env.local",
    _base_dir / ".env",
    Path(".env.local"),
    Path(".env"),
):
    if _candidate.is_file():
        load_dotenv(_candidate)


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("MEDSHIELD_DATA_DIR", Path(__file__).resolve().parents[1] / "data")))
    database_url: str = field(default_factory=lambda: os.environ.get("MEDSHIELD_DATABASE_URL", ''), repr=False)
    database_profile: str = field(default_factory=lambda: os.environ.get("MEDSHIELD_DATABASE_PROFILE", "local_offline"))
    master_key_b64: str = field(default_factory=lambda: os.environ.get("MEDSHIELD_MASTER_KEY", ''))
    vault_addr: str = field(default_factory=lambda: os.environ.get("VAULT_ADDR", ''))
    vault_token: str = field(default_factory=lambda: os.environ.get("VAULT_TOKEN", ''))
    cookie_secure: bool = field(default_factory=lambda: _bool("MEDSHIELD_COOKIE_SECURE", False))
    allowed_origins: tuple[str, ...] = field(default_factory=lambda: tuple(
        o for o in os.environ.get("MEDSHIELD_ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o))
    max_upload_mb: int = field(default_factory=lambda: int(os.environ.get("MEDSHIELD_MAX_UPLOAD_MB", "20")))
    sandbox: bool = field(default_factory=lambda: _bool("MEDSHIELD_SANDBOX", True))
    job_timeout_s: int = field(default_factory=lambda: int(os.environ.get("MEDSHIELD_JOB_TIMEOUT", "180")))
    session_minutes: int = field(default_factory=lambda: int(os.environ.get("MEDSHIELD_SESSION_MINUTES", "30")))
    stepup_minutes: int = field(default_factory=lambda: int(os.environ.get("MEDSHIELD_STEPUP_MINUTES", "5")))
    export_link_minutes: int = field(default_factory=lambda: int(os.environ.get("MEDSHIELD_EXPORT_MINUTES", "10")))
    allow_signup: bool = field(default_factory=lambda: _bool("MEDSHIELD_ALLOW_SIGNUP", True))
    seed_demo: bool = field(default_factory=lambda: _bool("MEDSHIELD_SEED_DEMO", False))
    demo_password: str = field(default_factory=lambda: os.environ.get("MEDSHIELD_DEMO_PASSWORD", "MedShield@2026"))
    firebase_project_id: str = field(default_factory=lambda: os.environ.get("FIREBASE_PROJECT_ID", ""))
    trocr_model_dir: str = field(default_factory=lambda: os.environ.get("MEDSHIELD_TROCR_MODEL_DIR", ""))

    @property
    def db_url(self) -> str:
        if self.database_profile not in ("local_offline", "production_onprem", "neon_dev", "docker_postgres"):
            raise ValueError("Unknown database profile")
        if self.database_profile == "docker_postgres":
            from sqlalchemy.engine import URL
            password = os.environ.get("MEDSHIELD_DB_PASSWORD", "")
            if not password:
                raise ValueError("MEDSHIELD_DB_PASSWORD is required for Docker PostgreSQL")
            return URL.create("postgresql+psycopg", username="medshield_app", password=password,
                              host="postgres", port=5432, database=os.environ.get("POSTGRES_DB", "medshield")).render_as_string(hide_password=False)
        if self.database_profile == "neon_dev":
            from sqlalchemy.engine import make_url

            if not self.database_url:
                raise ValueError("The neon_dev profile requires MEDSHIELD_DATABASE_URL")
            try:
                url = make_url(self.database_url)
            except Exception:
                raise ValueError("Invalid Neon database URL") from None
            if url.drivername not in ("postgresql", "postgresql+psycopg"):
                raise ValueError("The neon_dev profile requires PostgreSQL with psycopg")
            if url.query.get("sslmode") not in ("verify-full",) or url.query.get("channel_binding") != "require":
                raise ValueError("The neon_dev profile requires sslmode=verify-full and channel_binding=require")
            return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
        return self.database_url or f"sqlite:///{self.data_dir / 'medshield.db'}"

    @property
    def is_postgres(self) -> bool:
        return self.db_url.startswith("postgresql")


@lru_cache(maxsize=1)
def settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
