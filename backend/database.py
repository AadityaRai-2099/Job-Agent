"""SQLite connection, schema creation and CRUD helpers. All SQL is parameterized."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = "6"

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    date_of_birth TEXT,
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
-- only the single 'confirmed' version is "active".  PII-free by construction. The uploaded PDF itself lives ONLY encrypted, in resume_originals below.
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

-- The exact file the user uploaded, kept so it can be handed back unchanged. Fernet-encrypted with the PII key (the
-- file contains contact details); the filename is still never stored. Separate table so version reads stay light.
CREATE TABLE IF NOT EXISTS resume_originals (
    version_id  INTEGER PRIMARY KEY REFERENCES resume_profile_versions(id) ON DELETE CASCADE,
    pdf_enc     BLOB NOT NULL,
    sha256      TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

-- Phase 3: how a user searches (one profile per track/search), and an audit row per run (counts only, no content).
CREATE TABLE IF NOT EXISTS search_profiles (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    track_tag           TEXT NOT NULL,
    label               TEXT NOT NULL,
    search_terms        TEXT NOT NULL,                      -- JSON list, 1-3 terms
    job_type            TEXT NOT NULL CHECK (job_type IN ('internship','fulltime','parttime','contract')),
    location            TEXT NOT NULL,
    country             TEXT NOT NULL,
    work_modes          TEXT NOT NULL,                      -- JSON subset of remote/hybrid/onsite
    min_stipend_monthly INTEGER,
    currency            TEXT NOT NULL DEFAULT 'INR',
    sites               TEXT NOT NULL,                      -- JSON subset of the allowlisted site ids
    posted_within_days  INTEGER NOT NULL DEFAULT 14 CHECK (posted_within_days BETWEEN 1 AND 30),
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_search_profiles_user_track ON search_profiles(user_id, track_tag);

CREATE TABLE IF NOT EXISTS search_runs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    search_profile_id INTEGER REFERENCES search_profiles(id) ON DELETE SET NULL,
    track_tag         TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('running','completed','partial','failed')),
    params            TEXT NOT NULL,                        -- snapshot of the search parameters
    site_results      TEXT NOT NULL DEFAULT '{}',           -- per site/term: requested, returned, error code
    audit             TEXT NOT NULL DEFAULT '{}',           -- counts, rejection reasons, per-site check failures
    stored_count      INTEGER NOT NULL DEFAULT 0,
    started_at        TEXT NOT NULL,
    finished_at       TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_user ON search_runs(user_id, started_at);
"""


JOBS_SCHEMA = """
-- Every job belongs to exactly one track (the track of the search that found it). The same posting found by two
-- different tracks is stored twice on purpose, so data of one type can never bleed into another.
CREATE TABLE IF NOT EXISTS jobs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    track_tag           TEXT NOT NULL,
    search_profile_id   INTEGER REFERENCES search_profiles(id) ON DELETE SET NULL,
    run_id              INTEGER REFERENCES search_runs(id) ON DELETE SET NULL,
    site                TEXT NOT NULL,
    job_hash            TEXT NOT NULL,
    title               TEXT NOT NULL,
    company             TEXT,
    location            TEXT,
    job_url             TEXT NOT NULL,
    description         TEXT,
    job_type            TEXT,
    work_mode           TEXT NOT NULL DEFAULT 'unknown' CHECK (work_mode IN ('remote','hybrid','onsite','unknown')),
    salary_min          REAL,
    salary_max          REAL,
    salary_currency     TEXT,
    salary_interval     TEXT,
    salary_monthly_min  REAL,
    salary_monthly_max  REAL,
    date_posted         TEXT,
    listed_skills       TEXT NOT NULL DEFAULT '[]',
    company_url         TEXT,
    company_rating      REAL,
    trust_score         INTEGER NOT NULL CHECK (trust_score BETWEEN 0 AND 5),
    trust_checks        TEXT NOT NULL,
    risk_flags          TEXT NOT NULL DEFAULT '[]',
    matched_profile_id  INTEGER REFERENCES resume_profiles(id) ON DELETE SET NULL,
    match_score         REAL,
    match_status        TEXT NOT NULL DEFAULT 'pending' CHECK (match_status IN ('pending','matched','failed')),
    match_error         TEXT,
    match_evidence_json TEXT,
    tailored_json       TEXT,
    tailored_pdf_path   TEXT,
    status              TEXT NOT NULL DEFAULT 'discovered' CHECK (status IN
        ('discovered','matched','tailored','pending_approval','approved','submitted','rejected','failed')),
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    UNIQUE (user_id, track_tag, job_hash)
);
CREATE INDEX IF NOT EXISTS idx_jobs_user_track ON jobs(user_id, track_tag, status);
CREATE INDEX IF NOT EXISTS idx_jobs_run ON jobs(run_id);

-- Database-level guarantees that a job only ever links to data of its own track and owner.
CREATE TRIGGER IF NOT EXISTS jobs_resume_track_ins BEFORE INSERT ON jobs
WHEN NEW.matched_profile_id IS NOT NULL AND NOT EXISTS
    (SELECT 1 FROM resume_profiles WHERE id = NEW.matched_profile_id AND track_tag = NEW.track_tag AND user_id = NEW.user_id)
BEGIN SELECT RAISE(ABORT, 'job and resume profile must share track and owner'); END;

CREATE TRIGGER IF NOT EXISTS jobs_resume_track_upd BEFORE UPDATE OF matched_profile_id, track_tag, user_id ON jobs
WHEN NEW.matched_profile_id IS NOT NULL AND NOT EXISTS
    (SELECT 1 FROM resume_profiles WHERE id = NEW.matched_profile_id AND track_tag = NEW.track_tag AND user_id = NEW.user_id)
BEGIN SELECT RAISE(ABORT, 'job and resume profile must share track and owner'); END;

CREATE TRIGGER IF NOT EXISTS jobs_search_track_ins BEFORE INSERT ON jobs
WHEN NEW.search_profile_id IS NOT NULL AND NOT EXISTS
    (SELECT 1 FROM search_profiles WHERE id = NEW.search_profile_id AND track_tag = NEW.track_tag AND user_id = NEW.user_id)
BEGIN SELECT RAISE(ABORT, 'job and search profile must share track and owner'); END;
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
        if previous in ("1", "2"):
            _migrate_v2_to_v3(conn)
        _migrate_v3_to_v4(conn)
        conn.executescript(JOBS_SCHEMA)
        _migrate_v4_to_v5(conn)
        conn.execute("UPDATE search_runs SET status = 'failed', finished_at = ? WHERE status = 'running'", (now_iso(),))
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


def _migrate_v2_to_v3(conn) -> None:
    """The v2 jobs table had no write path (nothing ever populated it). Replace it; keep any rows in a backup table."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
    if cols and "track_tag" not in cols:
        if conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]:
            conn.execute("ALTER TABLE jobs RENAME TO jobs_v2_backup")
        else:
            conn.execute("DROP TABLE jobs")
    conn.commit()


def _migrate_v3_to_v4(conn) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    if "date_of_birth" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN date_of_birth TEXT")
    conn.commit()


def _migrate_v4_to_v5(conn) -> None:
    """Add bounded, resumable job-match state and source-attributed evidence."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
    if "match_status" not in cols:
        conn.execute(
            "ALTER TABLE jobs ADD COLUMN match_status TEXT NOT NULL DEFAULT 'pending' "
            "CHECK (match_status IN ('pending','matched','failed'))")
    if "match_error" not in cols:
        conn.execute("ALTER TABLE jobs ADD COLUMN match_error TEXT")
    if "match_evidence_json" not in cols:
        conn.execute("ALTER TABLE jobs ADD COLUMN match_evidence_json TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_match_batch ON jobs(user_id, run_id, match_status)")
    conn.commit()


# ---- users / sessions -------------------------------------------------------
def normalize_date_of_birth(value: str) -> str:
    """Validate a DOB entered as DD/MM/YYYY and return it in ISO format for storage."""
    try:
        dob = datetime.strptime(value, "%d/%m/%Y").date()
    except (TypeError, ValueError) as exc:
        raise ValueError("Date of birth must be a valid date in DD/MM/YYYY format") from exc
    if dob.strftime("%d/%m/%Y") != value:
        raise ValueError("Date of birth must be a valid date in DD/MM/YYYY format")
    if dob > datetime.now(timezone.utc).date():
        raise ValueError("Date of birth cannot be in the future")
    return dob.isoformat()


def age_from_date_of_birth(date_of_birth: str, today: date | None = None) -> int:
    dob = date.fromisoformat(date_of_birth)
    today = today or datetime.now(timezone.utc).date()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def is_adult(date_of_birth: str | None) -> bool:
    return date_of_birth is not None and age_from_date_of_birth(date_of_birth) >= 18


def create_first_user(conn, username: str, password_hash: str, date_of_birth: str) -> int | None:
    """Atomic: inserts only if the users table is empty (single-user registration)."""
    stored_dob = normalize_date_of_birth(date_of_birth)
    cur = conn.execute(
        "INSERT INTO users(username, password_hash, date_of_birth, created_at) "
        "SELECT ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM users)",
        (username, password_hash, stored_dob, now_iso()),
    )
    conn.commit()
    return cur.lastrowid if cur.rowcount else None


def create_user(conn, username: str, password_hash: str, date_of_birth: str | None = None) -> int:
    stored_dob = normalize_date_of_birth(date_of_birth) if date_of_birth is not None else None
    cur = conn.execute(
        "INSERT INTO users(username, password_hash, date_of_birth, created_at) VALUES (?, ?, ?, ?)",
        (username, password_hash, stored_dob, now_iso()),
    )
    conn.commit()
    return cur.lastrowid


def set_user_date_of_birth(conn, user_id: int, date_of_birth: str) -> bool:
    stored_dob = normalize_date_of_birth(date_of_birth)
    cur = conn.execute(
        "UPDATE users SET date_of_birth = ? WHERE id = ? AND date_of_birth IS NULL",
        (stored_dob, user_id),
    )
    conn.commit()
    return cur.rowcount > 0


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
        "SELECT s.user_id, u.username, u.date_of_birth FROM sessions s JOIN users u ON u.id = s.user_id "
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


# ---- resume_originals (the user's own uploaded PDF, encrypted) -----------------------------------------------
def put_original(conn, version_id: int, pdf_enc: bytes, sha256: str) -> None:
    conn.execute("INSERT OR REPLACE INTO resume_originals(version_id, pdf_enc, sha256, created_at) VALUES (?, ?, ?, ?)",
                 (version_id, pdf_enc, sha256, now_iso()))
    conn.commit()


def get_original(conn, user_id: int, version_id: int):
    """Encrypted original for a version, only if the version belongs to `user_id`."""
    return conn.execute(
        "SELECT o.pdf_enc, o.sha256 FROM resume_originals o JOIN resume_profile_versions v ON v.id = o.version_id "
        "JOIN resume_profiles p ON p.id = v.profile_id WHERE o.version_id = ? AND p.user_id = ?",
        (version_id, user_id)).fetchone()


def has_original(conn, version_id: int) -> bool:
    return conn.execute("SELECT 1 FROM resume_originals WHERE version_id = ?", (version_id,)).fetchone() is not None


def set_job_status(conn, user_id: int, job_id: int, new: str, allowed_from: tuple[str, ...]) -> bool:
    """Move a job to `new` only from one of `allowed_from` (atomic compare-and-set). The user's decisions go through here."""
    marks = ", ".join("?" for _ in allowed_from)
    cur = conn.execute(f"UPDATE jobs SET status = ?, updated_at = ? WHERE id = ? AND user_id = ? AND status IN ({marks})",
                       (new, now_iso(), job_id, user_id, *allowed_from))
    conn.commit()
    return cur.rowcount == 1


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


def list_latest_active_resume_versions(conn, user_id: int):
    """Return one confirmed version per active track, newest confirmed profile first within each track."""
    rows = conn.execute(
        "SELECT p.id AS profile_id, p.track_tag, v.version_no, v.anonymized_profile_json "
        "FROM resume_profiles p JOIN resume_profile_versions v ON v.profile_id = p.id "
        "WHERE p.user_id = ? AND p.is_active = 1 AND v.status = 'confirmed' "
        "ORDER BY p.track_tag, COALESCE(v.confirmed_at, v.created_at) DESC, p.id DESC",
        (user_id,)).fetchall()
    latest_by_track = {}
    for row in rows:
        latest_by_track.setdefault(row["track_tag"], row)
    return list(latest_by_track.values())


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


# ---- search_profiles (scoped by user_id) -----------------------------------------------------------------------
_SP_COLS = ("track_tag", "label", "search_terms", "job_type", "location", "country", "work_modes",
            "min_stipend_monthly", "currency", "sites", "posted_within_days")


def create_search_profile(conn, user_id: int, d: dict) -> int:
    ts = now_iso()
    cur = conn.execute(
        f"INSERT INTO search_profiles(user_id, {', '.join(_SP_COLS)}, created_at, updated_at) "
        f"VALUES (?, {', '.join('?' for _ in _SP_COLS)}, ?, ?)", (user_id, *[d[c] for c in _SP_COLS], ts, ts))
    conn.commit()
    return cur.lastrowid


def replace_search_profile(conn, user_id: int, profile_id: int, d: dict) -> bool:
    cur = conn.execute(
        f"UPDATE search_profiles SET {', '.join(f'{c} = ?' for c in _SP_COLS)}, updated_at = ? "
        f"WHERE id = ? AND user_id = ?", (*[d[c] for c in _SP_COLS], now_iso(), profile_id, user_id))
    conn.commit()
    return cur.rowcount > 0


def get_search_profile(conn, user_id: int, profile_id: int):
    return conn.execute("SELECT * FROM search_profiles WHERE id = ? AND user_id = ?", (profile_id, user_id)).fetchone()


def list_search_profiles(conn, user_id: int, track_tag: str | None = None):
    if track_tag:
        return conn.execute("SELECT * FROM search_profiles WHERE user_id = ? AND track_tag = ? ORDER BY id",
                            (user_id, track_tag)).fetchall()
    return conn.execute("SELECT * FROM search_profiles WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()


def delete_search_profile(conn, user_id: int, profile_id: int) -> bool:
    cur = conn.execute("DELETE FROM search_profiles WHERE id = ? AND user_id = ?", (profile_id, user_id))
    conn.commit()
    return cur.rowcount > 0


# ---- search_runs ----------------------------------------------------------------------------------------------
def start_run(conn, user_id: int, profile_id: int, track_tag: str, params_json: str, cooldown_s: int):
    """Atomically refuse if a run is in progress or the cooldown has not elapsed. Returns (verdict, value):
    ('ok', run_id) | ('running', None) | ('cooldown', retry_after_seconds)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT 1 FROM search_runs WHERE user_id = ? AND status = 'running'", (user_id,)).fetchone():
            conn.rollback()
            return "running", None
        last = conn.execute("SELECT started_at FROM search_runs WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                            (user_id,)).fetchone()
        if last and cooldown_s:
            elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(last["started_at"])).total_seconds()
            if elapsed < cooldown_s:
                conn.rollback()
                return "cooldown", max(1, int(cooldown_s - elapsed))
        cur = conn.execute(
            "INSERT INTO search_runs(user_id, search_profile_id, track_tag, status, params, started_at) "
            "VALUES (?, ?, ?, 'running', ?, ?)", (user_id, profile_id, track_tag, params_json, now_iso()))
        conn.commit()
        return "ok", cur.lastrowid
    except Exception:
        conn.rollback()
        raise


def finish_run(conn, run_id: int, status: str, site_results_json: str, audit_json: str, stored: int) -> None:
    conn.execute("UPDATE search_runs SET status = ?, site_results = ?, audit = ?, stored_count = ?, finished_at = ? "
                 "WHERE id = ?", (status, site_results_json, audit_json, stored, now_iso(), run_id))
    conn.commit()


def get_run(conn, user_id: int, run_id: int):
    return conn.execute("SELECT * FROM search_runs WHERE id = ? AND user_id = ?", (run_id, user_id)).fetchone()


def list_runs(conn, user_id: int, limit: int = 20):
    return conn.execute("SELECT * FROM search_runs WHERE user_id = ? ORDER BY id DESC LIMIT ?", (user_id, limit)).fetchall()


# ---- jobs (every query is scoped by user_id; track filters are explicit) -----------------------------------------
def known_job_hashes(conn, user_id: int, track_tag: str) -> set[str]:
    return {r[0] for r in conn.execute("SELECT job_hash FROM jobs WHERE user_id = ? AND track_tag = ?", (user_id, track_tag))}


_JOB_COLS = ("track_tag", "search_profile_id", "run_id", "site", "job_hash", "title", "company", "location", "job_url",
             "description", "job_type", "work_mode", "salary_min", "salary_max", "salary_currency", "salary_interval",
             "salary_monthly_min", "salary_monthly_max", "date_posted", "listed_skills", "company_url", "company_rating",
             "trust_score", "trust_checks", "risk_flags", "matched_profile_id", "match_score", "match_status",
             "match_error", "match_evidence_json")


def insert_jobs(conn, user_id: int, rows: list[dict]) -> int:
    """Parameterized bulk insert in one transaction. Duplicates (same user/track/hash) are skipped, not errors."""
    if not rows:
        return 0
    ts = now_iso()
    before = conn.total_changes
    conn.executemany(
        f"INSERT INTO jobs(user_id, {', '.join(_JOB_COLS)}, created_at, updated_at) "
        f"VALUES (?, {', '.join('?' for _ in _JOB_COLS)}, ?, ?) ON CONFLICT(user_id, track_tag, job_hash) DO NOTHING",
        [(user_id, *[r.get(c) for c in _JOB_COLS], ts, ts) for r in rows])
    conn.commit()
    return conn.total_changes - before


_JOB_ORDER = {
    "newest": "date_posted IS NULL, date_posted DESC, id DESC",
    "trust": "trust_score DESC, date_posted DESC, id DESC",
    "salary": "salary_monthly_max IS NULL, salary_monthly_max DESC, id DESC",
    "match": "match_score IS NULL, match_score DESC, trust_score DESC, date_posted DESC, id DESC",
}


def list_jobs(conn, user_id: int, *, track_tag=None, run_id=None, site=None, work_mode=None, min_trust=None,
              has_salary=None, status=None, sort="newest", limit=50, offset=0):
    where, args = ["user_id = ?"], [user_id]
    for col, val in (("track_tag", track_tag), ("run_id", run_id), ("site", site), ("work_mode", work_mode), ("status", status)):
        if val is not None:
            where.append(f"{col} = ?")
            args.append(val)
    if min_trust is not None:
        where.append("trust_score >= ?")
        args.append(min_trust)
    if has_salary is not None:
        where.append("salary_monthly_max IS NOT NULL" if has_salary else "salary_monthly_max IS NULL")
    clause = " AND ".join(where)
    order = _JOB_ORDER[sort]  # whitelist lookup; the sort value never reaches SQL directly
    total = conn.execute(f"SELECT COUNT(*) FROM jobs WHERE {clause}", args).fetchone()[0]
    rows = conn.execute(f"SELECT * FROM jobs WHERE {clause} ORDER BY {order} LIMIT ? OFFSET ?", (*args, limit, offset)).fetchall()
    return total, rows


def get_job(conn, user_id: int, job_id: int):
    return conn.execute("SELECT * FROM jobs WHERE id = ? AND user_id = ?", (job_id, user_id)).fetchone()


def list_pending_match_jobs(conn, user_id: int, run_id: int):
    return conn.execute(
        "SELECT * FROM jobs WHERE user_id = ? AND run_id = ? AND match_status = 'pending'",
        (user_id, run_id)).fetchall()


def update_job_match(conn, user_id: int, job_id: int, *, profile_id: int | None, score: int | None,
                     status: str, error: str | None, evidence_json: str | None,
                     job_status: str | None = None) -> bool:
    """`status` is the scoring state (match_status). `job_status`, when given, also advances the job's lifecycle
    status (e.g. 'matched' once the score clears the threshold); None leaves the lifecycle status untouched."""
    cur = conn.execute(
        "UPDATE jobs SET matched_profile_id = ?, match_score = ?, match_status = ?, match_error = ?, "
        "match_evidence_json = ?, status = COALESCE(?, status), updated_at = ? WHERE id = ? AND user_id = ?",
        (profile_id, score, status, error, evidence_json, job_status, now_iso(), job_id, user_id))
    conn.commit()
    return cur.rowcount > 0


def update_run_audit(conn, user_id: int, run_id: int, audit_json: str) -> bool:
    cur = conn.execute("UPDATE search_runs SET audit = ? WHERE id = ? AND user_id = ?",
                       (audit_json, run_id, user_id))
    conn.commit()
    return cur.rowcount > 0


def job_stats(conn, user_id: int):
    return conn.execute(
        "SELECT track_tag, COUNT(*) AS total, ROUND(AVG(trust_score), 2) AS avg_trust, "
        "SUM(salary_monthly_max IS NOT NULL) AS with_salary FROM jobs WHERE user_id = ? GROUP BY track_tag ORDER BY track_tag",
        (user_id,)).fetchall()
