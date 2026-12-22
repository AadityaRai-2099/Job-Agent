"""Password hashing, PII field encryption, session tokens, login rate limiting."""
from __future__ import annotations

import hashlib
import math
import secrets
import threading
import time
from collections import defaultdict, deque
from typing import Callable

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

_ph = PasswordHasher()  # argon2id defaults
_DUMMY_HASH = _ph.hash("timing-equalizer-not-a-real-password")


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(stored_hash: str | None, password: str) -> bool:
    """Always performs one argon2 verification so unknown users cost the same as wrong passwords."""
    try:
        _ph.verify(stored_hash or _DUMMY_HASH, password)
        return stored_hash is not None
    except (VerificationError, InvalidHashError):
        return False


class FieldCipher:
    """Fernet (AES-128-CBC + HMAC) wrapper for PII columns."""

    def __init__(self, key: str):
        self._f = Fernet(key.encode())

    def encrypt(self, value: str | None) -> str | None:
        return None if value is None else self._f.encrypt(value.encode()).decode()

    def decrypt(self, token: str | None) -> str | None:
        if token is None:
            return None
        try:
            return self._f.decrypt(token.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("PII decryption failed (wrong PII_ENCRYPTION_KEY or corrupted data)") from exc


    def encrypt_bytes(self, data: bytes) -> bytes:
        return self._f.encrypt(data)

    def decrypt_bytes(self, token: bytes) -> bytes:
        try:
            return self._f.decrypt(token)
        except InvalidToken as exc:
            raise ValueError("Decryption failed (wrong PII_ENCRYPTION_KEY or corrupted data)") from exc


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class LoginRateLimiter:
    """Sliding-window failure counter. In-memory: resets on restart (fine for a local single-user app)."""

    def __init__(self, max_attempts: int, window_seconds: int, clock: Callable[[], float] = time.monotonic):
        self.max_attempts, self.window, self._clock = max_attempts, window_seconds, clock
        self._fails: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str) -> deque[float]:
        q, cutoff = self._fails[key], self._clock() - self.window
        while q and q[0] <= cutoff:
            q.popleft()
        return q

    def retry_after(self, key: str) -> int:
        with self._lock:
            q = self._prune(key)
            if len(q) < self.max_attempts:
                return 0
            return max(1, math.ceil(q[0] + self.window - self._clock()))

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._prune(key).append(self._clock())

    def reset(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)
