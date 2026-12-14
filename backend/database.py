"""SQLite connection, schema creation and CRUD helpers. All SQL is parameterized."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = "1"

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,               -- sha256 of the cookie token; raw token is never stored
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- One row per user. Every value is Fernet ciphertext. Local only; never sent to an LLM.
CREATE TABLE IF NOT EXISTS pii_vault (
    user_id          INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    full_name_enc    TEXT NOT NULL,
    email_enc        TEXT NOT NULL,
    phone_enc        TEXT NOT NULL,
    linkedin_url_enc TEXT NOT NULL,
    github_url_enc   TEXT,
    portfolio_url_enc TEXT,
    other_links_enc  TEXT,
    updated_at       TEXT NOT NULL
);

-- Many per user: one base resume per track (ai_ml, frontend_web, full_stack, ...). PII-free by construction.
CREATE TABLE IF NOT EXISTS resume_profiles (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                 INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    track_tag               TEXT NOT NULL,
    label                   TEXT NOT NULL,
    target_roles            TEXT NOT NULL DEFAULT '[]',
    anonymized_profile_json TEXT NOT NULL,
    source_pdf_path         TEXT,              -- server-set only (Phase 2); never accepted from clients
    is_active               INTEGER NOT NULL DEFAULT 1,
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_profiles_user_track ON resume_profiles(user_id, track_tag);

-- Many per user. Populated from Phase 3 onward; table exists now so the FK to resume_profiles is enforced.
CREATE TABLE IF NOT EXISTS jobs (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_hash           TEXT NOT NULL,
    title              TEXT NOT NULL,
    company            TEXT,
    location           TEXT,
    job_url            TEXT,
    description        TEXT,
    matched_profile_id INTEGER REFERENCES resume_profiles(id) ON DELETE SET NULL,
    match_score        REAL,
    tailored_json      TEXT,
    tailored_pdf_path  TEXT,
    status             TEXT NOT NULL DEFAULT 'discovered' CHECK (status IN
        ('discovered','matched','tailored','pending_approval','approved','submitted','rejected','failed')),
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    UNIQUE (user_id, job_hash)
);
"""


def now_iso(delta: timedelta | None = None) -> str:
    return (datetime.now(timezone.utc) + (delta or timedelta())).isoformat(timespec="seconds")


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
        conn.commit()
    finally:
        conn.close()
    try:
        db_path.chmod(0o600)
    except OSError:
        pass


# ---- users / sessions -------------------------------------------------------
def create_first_user(conn, username: str, password_hash: str) -> int | None:
    """Atomic: inserts only if the users table is empty (single-user registration)."""
    cur = conn.execute(
        "INSERT INTO users(username, password_hash, created_at) "
        "SELECT ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM users)",
        (username, password_hash, now_iso()),
    )
    conn.commit()
    return cur.lastrowid if cur.rowcount else None


def create_user(conn, username: str, password_hash: str) -> int:
    cur = conn.execute(
        "INSERT INTO users(username, password_hash, created_at) VALUES (?, ?, ?)",
        (username, password_hash, now_iso()),
    )
    conn.commit()
    return cur.lastrowid


def get_user_by_username(conn, username: str):
    return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def create_session(conn, token_hash: str, user_id: int, expires_at: str) -> None:
    conn.execute(
        "INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token_hash, user_id, now_iso(), expires_at),
    )
    conn.commit()


def get_valid_session(conn, token_hash: str):
    return conn.execute(
        "SELECT s.user_id, u.username FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ?",
        (token_hash, now_iso()),
    ).fetchone()


def delete_session(conn, token_hash: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
    conn.commit()


def purge_expired_sessions(conn) -> None:
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_iso(),))
    conn.commit()


# ---- pii_vault (callers pass/receive ciphertext only) ------------------------
_PII_COLS = ("full_name_enc", "email_enc", "phone_enc", "linkedin_url_enc",
             "github_url_enc", "portfolio_url_enc", "other_links_enc")


def upsert_pii(conn, user_id: int, enc: dict) -> None:
    values = [enc.get(c) for c in _PII_COLS]
    conn.execute(
        f"INSERT INTO pii_vault(user_id, {', '.join(_PII_COLS)}, updated_at) "
        f"VALUES (?, {', '.join('?' for _ in _PII_COLS)}, ?) "
        f"ON CONFLICT(user_id) DO UPDATE SET "
        f"{', '.join(f'{c} = excluded.{c}' for c in _PII_COLS)}, updated_at = excluded.updated_at",
        (user_id, *values, now_iso()),
    )
    conn.commit()


def get_pii_row(conn, user_id: int):
    return conn.execute("SELECT * FROM pii_vault WHERE user_id = ?", (user_id,)).fetchone()


# ---- resume_profiles (every query is scoped by user_id) ----------------------
def create_profile(conn, user_id: int, track_tag: str, label: str, target_roles_json: str,
                   profile_json: str, is_active: bool) -> int:
    ts = now_iso()
    cur = conn.execute(
        "INSERT INTO resume_profiles(user_id, track_tag, label, target_roles, anonymized_profile_json, "
        "is_active, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, track_tag, label, target_roles_json, profile_json, int(is_active), ts, ts),
    )
    conn.commit()
    return cur.lastrowid


def list_profiles(conn, user_id: int, track_tag: str | None = None):
    if track_tag:
        return conn.execute(
            "SELECT * FROM resume_profiles WHERE user_id = ? AND track_tag = ? ORDER BY id", (user_id, track_tag)
        ).fetchall()
    return conn.execute("SELECT * FROM resume_profiles WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()


def get_profile(conn, user_id: int, profile_id: int):
    return conn.execute(
        "SELECT * FROM resume_profiles WHERE id = ? AND user_id = ?", (profile_id, user_id)
    ).fetchone()


_UPDATABLE = {"label", "target_roles", "anonymized_profile_json", "is_active"}


def update_profile(conn, user_id: int, profile_id: int, fields: dict) -> bool:
    cols = [c for c in fields if c in _UPDATABLE]  # column names come from this whitelist, never from clients
    if not cols:
        return False
    sets = ", ".join(f"{c} = ?" for c in cols)
    cur = conn.execute(
        f"UPDATE resume_profiles SET {sets}, updated_at = ? WHERE id = ? AND user_id = ?",
        (*[fields[c] for c in cols], now_iso(), profile_id, user_id),
    )
    conn.commit()
    return cur.rowcount > 0


def delete_profile(conn, user_id: int, profile_id: int) -> bool:
    cur = conn.execute("DELETE FROM resume_profiles WHERE id = ? AND user_id = ?", (profile_id, user_id))
    conn.commit()
    return cur.rowcount > 0
