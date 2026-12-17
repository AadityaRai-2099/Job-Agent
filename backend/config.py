"""Settings loaded from environment. Fails loudly on missing/invalid secrets."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from cryptography.fernet import Fernet
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    pii_encryption_key: str = field(repr=False)
    db_path: Path
    storage_dir: Path
    allowed_origins: tuple[str, ...]
    session_ttl_hours: int = 12
    cookie_secure: bool = False
    allow_registration: bool = True
    login_max_attempts: int = 5
    login_window_seconds: int = 900
    enable_docs: bool = False
    gemini_api_key: str | None = field(default=None, repr=False)
    gemini_model: str | None = None  # blank on purpose: the user fills GEMINI_MODEL in .env
    gemini_max_retries: int = 2
    max_upload_bytes: int = 5 * 1024 * 1024
    max_pdf_pages: int = 5
    pdf_timeout_seconds: int = 20
    max_jobs_per_run: int = 50          # hard cap on jobs stored per search run
    scrape_overfetch_pct: int = 200     # candidate pool = cap * this / 100, so rejected jobs can be replaced
    scrape_max_rounds: int = 2          # extra paging rounds if the pool is exhausted by discards
    scrape_cooldown_seconds: int = 600  # minimum gap between a user's search runs
    scrape_timeout_seconds: int = 240   # per site call; the worker process is killed after this
    scrape_site_delay_seconds: int = 3  # polite pause between site calls (jittered up to 2x)
    min_trust_score: int = 3            # jobs scoring below this (0-5) are discarded


def _bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name)
    return default if raw is None or raw == "" else raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(env: Mapping[str, str], name: str, default: int, lo: int, hi: int) -> int:
    raw = env.get(name)
    try:
        val = default if raw is None or raw == "" else int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if not lo <= val <= hi:
        raise ConfigError(f"{name} must be between {lo} and {hi}")
    return val


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    if env is None:
        load_dotenv(BASE_DIR.parent / ".env")
        env = os.environ

    key = env.get("PII_ENCRYPTION_KEY", "").strip()
    if not key:
        raise ConfigError("PII_ENCRYPTION_KEY is required (run: python scripts/gen_env.py)")
    try:
        Fernet(key.encode())
    except Exception as exc:  # noqa: BLE001
        raise ConfigError("PII_ENCRYPTION_KEY is not a valid Fernet key") from exc

    origins = tuple(o.strip() for o in env.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip())
    if not origins or "*" in origins:
        raise ConfigError("ALLOWED_ORIGINS must be an explicit list (no wildcard; cookies are credentialed)")

    storage_dir = Path(env.get("STORAGE_DIR") or BASE_DIR / "storage").resolve()
    db_path = Path(env.get("DB_PATH") or storage_dir / "agent.db").resolve()

    return Settings(
        pii_encryption_key=key,
        db_path=db_path,
        storage_dir=storage_dir,
        allowed_origins=origins,
        session_ttl_hours=_int(env, "SESSION_TTL_HOURS", 12, 1, 168),
        cookie_secure=_bool(env, "COOKIE_SECURE", False),
        allow_registration=_bool(env, "ALLOW_REGISTRATION", True),
        login_max_attempts=_int(env, "LOGIN_MAX_ATTEMPTS", 5, 1, 100),
        login_window_seconds=_int(env, "LOGIN_WINDOW_SECONDS", 900, 10, 86400),
        enable_docs=_bool(env, "ENABLE_DOCS", False),
        gemini_api_key=(env.get("GEMINI_API_KEY") or "").strip() or None,
        gemini_model=(env.get("GEMINI_MODEL") or "").strip() or None,
        gemini_max_retries=_int(env, "GEMINI_MAX_RETRIES", 2, 0, 5),
        max_upload_bytes=_int(env, "MAX_UPLOAD_BYTES", 5 * 1024 * 1024, 1024, 50 * 1024 * 1024),
        max_pdf_pages=_int(env, "MAX_PDF_PAGES", 5, 1, 30),
        pdf_timeout_seconds=_int(env, "PDF_TIMEOUT_SECONDS", 20, 1, 120),
        max_jobs_per_run=_int(env, "MAX_JOBS_PER_RUN", 50, 1, 100),
        scrape_overfetch_pct=_int(env, "SCRAPE_OVERFETCH_PCT", 200, 100, 400),
        scrape_max_rounds=_int(env, "SCRAPE_MAX_ROUNDS", 2, 1, 4),
        scrape_cooldown_seconds=_int(env, "SCRAPE_COOLDOWN_SECONDS", 600, 0, 86400),
        scrape_timeout_seconds=_int(env, "SCRAPE_TIMEOUT_SECONDS", 240, 10, 900),
        scrape_site_delay_seconds=_int(env, "SCRAPE_SITE_DELAY_SECONDS", 3, 0, 30),
        min_trust_score=_int(env, "MIN_TRUST_SCORE", 3, 0, 5),
    )
