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
