import pytest
from cryptography.fernet import Fernet

from backend.config import ConfigError, load_settings

KEY = Fernet.generate_key().decode()


def test_missing_key_fails_loudly():
    with pytest.raises(ConfigError, match="PII_ENCRYPTION_KEY"):
        load_settings({})


def test_invalid_key_rejected():
    with pytest.raises(ConfigError, match="valid Fernet"):
        load_settings({"PII_ENCRYPTION_KEY": "not-a-key"})


def test_wildcard_origin_rejected():
    with pytest.raises(ConfigError, match="ALLOWED_ORIGINS"):
        load_settings({"PII_ENCRYPTION_KEY": KEY, "ALLOWED_ORIGINS": "*"})


def test_bad_int_rejected():
    with pytest.raises(ConfigError):
        load_settings({"PII_ENCRYPTION_KEY": KEY, "SESSION_TTL_HOURS": "abc"})
    with pytest.raises(ConfigError):
        load_settings({"PII_ENCRYPTION_KEY": KEY, "LOGIN_MAX_ATTEMPTS": "0"})


def test_secure_defaults_and_secret_not_in_repr():
    s = load_settings({"PII_ENCRYPTION_KEY": KEY, "GEMINI_API_KEY": "sekret"})
    assert s.enable_docs is False and s.allowed_origins == ("http://localhost:5173",)
    assert KEY not in repr(s) and "sekret" not in repr(s)


def test_gemini_model_blank_means_none_and_limits_have_defaults():
    s = load_settings({"PII_ENCRYPTION_KEY": KEY, "GEMINI_MODEL": "", "GEMINI_API_KEY": ""})
    assert s.gemini_model is None and s.gemini_api_key is None
    assert s.max_pdf_pages == 5 and s.max_upload_bytes == 5 * 1024 * 1024 and s.gemini_max_retries == 2
    assert load_settings({"PII_ENCRYPTION_KEY": KEY, "GEMINI_MODEL": "my-model"}).gemini_model == "my-model"


def test_upload_limits_validated():
    with pytest.raises(ConfigError):
        load_settings({"PII_ENCRYPTION_KEY": KEY, "MAX_PDF_PAGES": "0"})


def test_scrape_settings_defaults_and_bounds():
    s = load_settings({"PII_ENCRYPTION_KEY": KEY})
    assert s.max_jobs_per_run == 50 and s.min_trust_score == 3 and s.scrape_overfetch_pct == 200 and s.scrape_max_rounds == 2
    for bad in ({"MAX_JOBS_PER_RUN": "0"}, {"MIN_TRUST_SCORE": "6"}, {"SCRAPE_OVERFETCH_PCT": "50"}, {"SCRAPE_TIMEOUT_SECONDS": "1"}):
        with pytest.raises(ConfigError):
            load_settings({"PII_ENCRYPTION_KEY": KEY, **bad})
