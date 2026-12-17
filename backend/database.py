"""SQLite connection, schema creation and CRUD helpers. All SQL is parameterized."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = "2"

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

-- One row per resume identity (e.g. "AI/ML resume"). Content lives in resume_profile_versions.
CREATE TABLE IF NOT EXISTS resume_profiles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    track_tag   TEXT NOT NULL,
    label       TEXT NOT NULL,
    target_roles TEXT NOT NULL DEFAULT '[]',
    is_active   INTEGER NOT NULL DEFAULT 1,      -- enabled for matching; not the same as "active version"
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_profiles_user_track ON resume_profiles(user_id, track_tag);

-- Immutable versions. Old versions are kept forever (until the profile is deleted) but never read by the pipeline:
-- only the single 'confirmed' version is "active".  PII-free by construction. Original PDFs are never stored.
CREATE TABLE IF NOT EXISTS resume_profile_versions (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id              INTEGER NOT NULL REFERENCES resume_profiles(id) ON DELETE CASCADE,
    version_no              INTEGER NOT NULL,
    status                  TEXT NOT NULL CHECK (status IN ('draft','confirmed','superseded')),
    anonymized_profile_json TEXT NOT NULL,
    schema_version          TEXT NOT NULL,
    source_sha256           TEXT,                -- hash of the uploaded PDF; the filename is never stored
    parser_meta             TEXT NOT NULL DEFAULT '{}',
    created_at              TEXT NOT NULL,
    confirmed_at            TEXT,
    UNIQUE (profile_id, version_no)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_confirmed_per_profile
    ON resume_profile_versions(profile_id) WHERE status = 'confirmed';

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
        has_meta = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'schema_meta'").fetchone()
        row = conn.execute("SELECT value FROM schema_meta WHERE key = 'schema_version'").fetchone() if has_meta else None
        previous = row[0] if row else None
        conn.executescript(SCHEMA)
        if previous == "1":
            _migrate_v1_to_v2(conn)
        conn.execute(
            "INSERT INTO schema_meta(key, value) VALUES ('schema_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (SCHEMA_VERSION,))
        conn.commit()
    finally:
        conn.close()
    try:
        db_path.chmod(0o600)
    except OSError:
        pass


def _migrate_v1_to_v2(conn) -> None:
    """Phase 1 stored resume JSON on resume_profiles. Move it into version 1 (confirmed) and drop the old columns."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(resume_profiles)")}
    if "anonymized_profile_json" in cols:
        conn.execute(
            "INSERT INTO resume_profile_versions(profile_id, version_no, status, anonymized_profile_json, "
            "schema_version, parser_meta, created_at, confirmed_at) "
            "SELECT id, 1, 'confirmed', anonymized_profile_json, '1', '{\"migrated_from\": \"schema_v1\"}', "
            "created_at, created_at FROM resume_profiles")
        conn.execute("ALTER TABLE resume_profiles DROP COLUMN anonymized_profile_json")
    if "source_pdf_path" in cols:
        conn.execute("ALTER TABLE resume_profiles DROP COLUMN source_pdf_path")
    conn.commit()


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
def create_profile(conn, user_id: int, track_tag: str, label: str, target_roles_json: str, is_active: bool = True) -> int:
    ts = now_iso()
    cur = conn.execute(
        "INSERT INTO resume_profiles(user_id, track_tag, label, target_roles, is_active, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, track_tag, label, target_roles_json, int(is_active), ts, ts),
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


_UPDATABLE = {"label", "target_roles", "is_active"}


def update_profile_meta(conn, user_id: int, profile_id: int, fields: dict) -> bool:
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


# ---- resume_profile_versions (callers verify profile ownership first, except get_active_version) -------------
def add_version(conn, profile_id: int, profile_json: str, schema_version: str,
                source_sha256: str | None, parser_meta_json: str) -> int:
    """Append a new immutable DRAFT. Earlier unconfirmed drafts are marked superseded (kept, not deleted)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("UPDATE resume_profile_versions SET status = 'superseded' WHERE profile_id = ? AND status = 'draft'",
                     (profile_id,))
        n = conn.execute("SELECT COALESCE(MAX(version_no), 0) + 1 FROM resume_profile_versions WHERE profile_id = ?",
                         (profile_id,)).fetchone()[0]
        conn.execute(
            "INSERT INTO resume_profile_versions(profile_id, version_no, status, anonymized_profile_json, "
            "schema_version, source_sha256, parser_meta, created_at) VALUES (?, ?, 'draft', ?, ?, ?, ?, ?)",
            (profile_id, n, profile_json, schema_version, source_sha256, parser_meta_json, now_iso()),
        )
        conn.commit()
        return n
    except Exception:
        conn.rollback()
        raise


def list_versions(conn, profile_id: int):
    return conn.execute("SELECT * FROM resume_profile_versions WHERE profile_id = ? ORDER BY version_no", (profile_id,)).fetchall()


def get_version(conn, profile_id: int, version_no: int):
    return conn.execute("SELECT * FROM resume_profile_versions WHERE profile_id = ? AND version_no = ?",
                        (profile_id, version_no)).fetchone()


def get_latest_version(conn, profile_id: int):
    return conn.execute("SELECT * FROM resume_profile_versions WHERE profile_id = ? ORDER BY version_no DESC LIMIT 1",
                        (profile_id,)).fetchone()


def get_active_version(conn, user_id: int, profile_id: int):
    """THE gateway for every downstream phase (matching, tailoring). Returns only the confirmed version,
    never a draft or a superseded one, and only for the owning user."""
    return conn.execute(
        "SELECT v.* FROM resume_profile_versions v JOIN resume_profiles p ON p.id = v.profile_id "
        "WHERE v.profile_id = ? AND p.user_id = ? AND v.status = 'confirmed'", (profile_id, user_id)).fetchone()


def activate_version(conn, profile_id: int, version_no: int) -> bool:
    """Confirm a draft, or explicitly restore an older version. The previously confirmed one becomes superseded."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        if not conn.execute("SELECT 1 FROM resume_profile_versions WHERE profile_id = ? AND version_no = ?",
                            (profile_id, version_no)).fetchone():
            conn.rollback()
            return False
        conn.execute("UPDATE resume_profile_versions SET status = 'superseded' WHERE profile_id = ? AND status = 'confirmed'",
                     (profile_id,))
        conn.execute("UPDATE resume_profile_versions SET status = 'confirmed', confirmed_at = ? "
                     "WHERE profile_id = ? AND version_no = ?", (now_iso(), profile_id, version_no))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
