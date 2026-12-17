import sqlite3

from backend import database as db

V1_RESUME_TABLE = """
CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO schema_meta VALUES ('schema_version', '1');
CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE resume_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    track_tag TEXT NOT NULL, label TEXT NOT NULL, target_roles TEXT NOT NULL DEFAULT '[]',
    anonymized_profile_json TEXT NOT NULL, source_pdf_path TEXT, is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
INSERT INTO users VALUES (1, 'asha', 'x', '2026-01-01T00:00:00+00:00');
INSERT INTO resume_profiles VALUES (1, 1, 'ai_ml', 'Old resume', '[]', '{"summary": "legacy content"}', NULL, 1,
    '2026-01-02T00:00:00+00:00', '2026-01-02T00:00:00+00:00');
"""


def test_v1_database_migrates_without_losing_resume_content(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(V1_RESUME_TABLE)
    conn.commit()
    conn.close()

    db.init_db(path)
    db.init_db(path)  # idempotent

    conn = db.connect(path)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(resume_profiles)")}
    assert "anonymized_profile_json" not in cols and "source_pdf_path" not in cols
    v = db.get_active_version(conn, 1, 1)
    assert v["version_no"] == 1 and v["status"] == "confirmed" and "legacy content" in v["anonymized_profile_json"]
    assert conn.execute("select value from schema_meta where key='schema_version'").fetchone()[0] == "5"
    assert conn.execute("select count(*) from resume_profile_versions").fetchone()[0] == 1
    job_cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
    assert {"track_tag", "match_status", "match_evidence_json"} <= job_cols  # chained v1 -> v5


def test_fresh_database_starts_at_v4(tmp_path):
    db.init_db(tmp_path / "new.db")
    conn = db.connect(tmp_path / "new.db")
    assert "date_of_birth" in {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    assert conn.execute("select value from schema_meta where key='schema_version'").fetchone()[0] == "5"


def test_v3_database_migrates_user_date_of_birth_column(tmp_path):
    path = tmp_path / "v3.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT INTO schema_meta VALUES ('schema_version', '3');
        CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
        INSERT INTO users VALUES (1, 'asha', 'hash', '2026-01-01T00:00:00+00:00');
    """)
    conn.commit()
    conn.close()

    db.init_db(path)
    conn = db.connect(path)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    assert "date_of_birth" in cols
    assert conn.execute("select date_of_birth from users where id=1").fetchone()[0] is None
    assert conn.execute("select value from schema_meta where key='schema_version'").fetchone()[0] == "5"


V2_JOBS = """
CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO schema_meta VALUES ('schema_version', '2');
INSERT INTO users VALUES (1, 'asha', 'x', '2026-01-01T00:00:00+00:00');
CREATE TABLE jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, job_hash TEXT NOT NULL, title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'discovered', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
"""


def test_v2_to_v3_replaces_empty_jobs_table(tmp_path):
    path = tmp_path / "v2.db"
    conn = sqlite3.connect(path)
    conn.executescript(V2_JOBS)
    conn.commit(); conn.close()
    db.init_db(path)
    conn = db.connect(path)
    assert "track_tag" in {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
    assert not conn.execute("select 1 from sqlite_master where name='jobs_v2_backup'").fetchone()


def test_v2_to_v3_keeps_old_rows_in_a_backup_table(tmp_path):
    path = tmp_path / "v2b.db"
    conn = sqlite3.connect(path)
    conn.executescript(V2_JOBS + "INSERT INTO jobs VALUES (1, 1, 'h', 'Old job', 'discovered', 't', 't');")
    conn.commit(); conn.close()
    db.init_db(path)
    conn = db.connect(path)
    assert conn.execute("select title from jobs_v2_backup").fetchone()[0] == "Old job"
    assert conn.execute("select count(*) from jobs").fetchone()[0] == 0


def test_stale_running_runs_are_failed_on_startup(tmp_path):
    path = tmp_path / "s.db"
    db.init_db(path)
    conn = db.connect(path)
    db.create_user(conn, "asha", "x")
    conn.execute("insert into search_runs(user_id, track_tag, status, params, started_at) values (1,'ai_ml','running','{}','2026-01-01T00:00:00+00:00')")
    conn.commit()
    db.init_db(path)
    assert conn.execute("select status from search_runs").fetchone()[0] == "failed"
