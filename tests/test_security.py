import pytest

from backend.security import FieldCipher, LoginRateLimiter, hash_password, hash_token, new_session_token, verify_password
from cryptography.fernet import Fernet


def test_password_hash_is_argon2id_and_verifies():
    h = hash_password("correct-horse-battery")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "correct-horse-battery")
    assert not verify_password(h, "wrong")


def test_unknown_user_never_verifies():
    assert not verify_password(None, "anything")
    assert not verify_password(None, "timing-equalizer-not-a-real-password")


def test_cipher_roundtrip_and_wrong_key():
    c = FieldCipher(Fernet.generate_key().decode())
    token = c.encrypt("secret@example.com")
    assert "secret" not in token and c.decrypt(token) == "secret@example.com"
    assert c.encrypt(None) is None and c.decrypt(None) is None
    with pytest.raises(ValueError):
        FieldCipher(Fernet.generate_key().decode()).decrypt(token)


def test_session_tokens_unique_and_hashed():
    a, b = new_session_token(), new_session_token()
    assert a != b and len(a) >= 40 and hash_token(a) != a and len(hash_token(a)) == 64


def test_rate_limiter_blocks_then_recovers():
    now = [0.0]
    rl = LoginRateLimiter(3, 100, clock=lambda: now[0])
    for _ in range(3):
        assert rl.retry_after("k") == 0
        rl.record_failure("k")
    assert rl.retry_after("k") > 0
    now[0] = 101
    assert rl.retry_after("k") == 0


def test_rate_limiter_reset_and_isolation():
    rl = LoginRateLimiter(1, 100, clock=lambda: 0.0)
    rl.record_failure("a")
    assert rl.retry_after("a") > 0 and rl.retry_after("b") == 0
    rl.reset("a")
    assert rl.retry_after("a") == 0
