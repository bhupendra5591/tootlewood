"""Env-based config for every service in the monorepo. No hardcoded secrets —
values come from the process environment / a local .env file (see .env.example)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

# Anchored to the repo root regardless of CWD — services run `alembic` and
# `uvicorn` from their own subdirectories, where a relative ".env" would miss.
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_ENV_FILE), env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"

    # Postgres — see spec.md §3 for the schema this backs
    database_url: str = "postgresql://tootlewood:tootlewood@localhost:5432/tootlewood"

    # Redis — Celery broker/result backend
    redis_url: str = "redis://localhost:6379/0"

    # MinIO (S3-compatible, local/free — architecture.md §4.4). Do not point this
    # at a paid S3 bucket without approval (CLAUDE.md "Always ask before").
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "tootlewood-assets"
    minio_secure: bool = False

    # Auth — JWT + email/password is the MVP baseline (architecture.md §8)
    jwt_secret_key: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 60

    # Stock-footage adapter (architecture.md §4.4) — free-tier APIs only
    pexels_api_key: Optional[str] = None
    pixabay_api_key: Optional[str] = None

    # Rate limiting (architecture.md §8) — requests per minute per user
    rate_limit_per_minute: int = 20

    # apps/web's origin, for CORS — the only client the gateway expects
    web_origin: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
