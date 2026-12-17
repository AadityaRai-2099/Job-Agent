"""Phase 1 behaviours, adapted to Phase 2's versioned model (manual JSON path creates a DRAFT; activate to use it)."""
import copy
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend import database as db
from backend.security import hash_password
from samples import AI_ML, BY_TRACK, FRONTEND


def make(client, track="ai_ml", sample=None, activate=False, **extra):
    body = {"track_tag": track, "label": f"{track} base", "target_roles": ["ML Intern"], "parsed_json": sample or BY_TRACK[track], **extra}
    r = client.post("/resume-profiles", json=body)
    if activate and r.status_code == 201:
        assert client.post(f"/resume-profiles/{r.json()['id']}/versions/1/activate").status_code == 200
    return r


def test_requires_vault_first(client):
    assert make(client).status_code == 409


def test_manual_create_is_a_draft_until_activated(client_pii):
    r = make(client_pii).json()
    assert r["active_version_no"] is None and r["parsed_json"] is None and r["latest_status"] == "draft"
    client_pii.post(f"/resume-profiles/{r['id']}/versions/1/activate")
    r = client_pii.get(f"/resume-profiles/{r['id']}").json()
    assert r["active_version_no"] == 1 and r["parsed_json"]["summary"] == AI_ML["summary"]


def test_one_to_many_per_track(client_pii):
    ids = [make(client_pii, t).json()["id"] for t in BY_TRACK]
    make(client_pii, "ai_ml")  # a second AI/ML resume is allowed
    rows = client_pii.get("/resume-profiles").json()
    assert len(rows) == 4 and len(set(ids)) == 3 and {r["track_tag"] for r in rows} == set(BY_TRACK)
    assert len(client_pii.get("/resume-profiles", params={"track_tag": "ai_ml"}).json()) == 2


def test_wrong_track_and_unknown_track_rejected(client_pii):
    assert make(client_pii, "ai_ml", FRONTEND).status_code == 422
    assert make(client_pii, "frontend_web", AI_ML).status_code == 422
    assert make(client_pii, "data_science", AI_ML).status_code == 422


def test_pii_in_resume_json_rejected_fail_closed(client_pii):
    for leak in ("asha.verma@example.com", "Asha Verma", "98765 43210", "linkedin.com/in/asha-verma-dev", "Verma"):
        bad = copy.deepcopy(AI_ML)
        bad["experience"][0]["bullets"] = [f"Reach me: {leak}"]
        r = make(client_pii, "ai_ml", bad)
        assert r.status_code == 422 and r.json()["detail"]["error"] == "pii_detected", leak
        assert leak not in r.text
    assert client_pii.get("/resume-profiles").json() == []


def test_client_cannot_set_unknown_or_path_fields(client_pii):
    assert make(client_pii, source_pdf_path="../../etc/passwd").status_code == 422


def test_track_immutable_and_meta_patch(client_pii):
    pid = make(client_pii).json()["id"]
    assert client_pii.patch(f"/resume-profiles/{pid}", json={"track_tag": "full_stack"}).status_code == 422
    assert client_pii.patch(f"/resume-profiles/{pid}", json={"parsed_json": FRONTEND}).status_code == 422  # content = versions only
    ok = client_pii.patch(f"/resume-profiles/{pid}", json={"label": "Renamed", "is_active": False}).json()
    assert ok["label"] == "Renamed" and ok["is_active"] is False


def test_new_version_validates_against_original_track_and_vault(client_pii):
    pid = make(client_pii, "ai_ml").json()["id"]
    assert client_pii.post(f"/resume-profiles/{pid}/versions", json={"parsed_json": FRONTEND}).status_code == 422
    leaky = copy.deepcopy(AI_ML)
    leaky["summary"] = "mail asha.verma@example.com"
    assert client_pii.post(f"/resume-profiles/{pid}/versions", json={"parsed_json": leaky}).status_code == 422
    assert client_pii.post(f"/resume-profiles/{pid}/versions", json={"parsed_json": AI_ML}).status_code == 201


def test_delete(client_pii):
    pid = make(client_pii).json()["id"]
    assert client_pii.delete(f"/resume-profiles/{pid}").status_code == 204
    assert client_pii.get(f"/resume-profiles/{pid}").status_code == 404
    assert client_pii.delete(f"/resume-profiles/{pid}").status_code == 404


def test_tracks_endpoint_exposes_schemas(client_pii):
    data = client_pii.get("/tracks").json()
    assert {t["slug"] for t in data} == set(BY_TRACK) and all("properties" in t["json_schema"] and t["schema_version"] for t in data)


def test_user_isolation(client_pii, app, settings):
    pid = make(client_pii, activate=True).json()["id"]
    conn = db.connect(settings.db_path)
    db.create_user(conn, "mallory", hash_password("mallory-long-password"))
    other = TestClient(app)
    assert other.post("/auth/login", json={"username": "mallory", "password": "mallory-long-password"}).status_code == 200
    assert other.get("/resume-profiles").json() == []
    for call in (other.get(f"/resume-profiles/{pid}"), other.get(f"/resume-profiles/{pid}/versions"),
                 other.get(f"/resume-profiles/{pid}/versions/1"), other.post(f"/resume-profiles/{pid}/versions/1/activate"),
                 other.patch(f"/resume-profiles/{pid}", json={"label": "pwn"}), other.delete(f"/resume-profiles/{pid}"),
                 other.post(f"/resume-profiles/{pid}/versions", json={"parsed_json": AI_ML})):
        assert call.status_code == 404
    assert db.get_active_version(conn, 2, pid) is None  # downstream gateway is user-scoped too
    assert client_pii.get(f"/resume-profiles/{pid}").json()["label"] != "pwn"


def test_sql_injection_payloads_are_inert(client_pii, settings):
    evil = "x'); DROP TABLE users;--"
    r = client_pii.post("/resume-profiles", json={"track_tag": "ai_ml", "label": evil, "parsed_json": AI_ML})
    assert r.status_code == 201 and r.json()["label"] == evil
    assert client_pii.get("/auth/me").status_code == 200
    assert client_pii.get("/resume-profiles/1 OR 1=1").status_code == 422
    tables = {r[0] for r in sqlite3.connect(settings.db_path).execute("select name from sqlite_master where type='table'")}
    assert {"users", "resume_profiles", "resume_profile_versions", "pii_vault", "jobs", "sessions"} <= tables


def test_foreign_keys_and_cascades(client_pii, settings):
    pid = make(client_pii, activate=True).json()["id"]
    conn = db.connect(settings.db_path)
    uid = conn.execute("select id from users").fetchone()[0]
    ins = "insert into jobs(user_id, job_hash, title, {c}created_at, updated_at) values (?,?,?,{q}?,?)"
    conn.execute(ins.format(c="matched_profile_id, ", q="?,"), (uid, "h1", "ML Intern", pid, db.now_iso(), db.now_iso()))
    conn.commit()
    for stmt, args in [
        (ins.format(c="matched_profile_id, ", q="?,"), (uid, "h2", "x", 9999, db.now_iso(), db.now_iso())),   # dangling profile
        (ins.format(c="", q=""), (uid, "h1", "dup", db.now_iso(), db.now_iso())),                            # duplicate job
        ("insert into jobs(user_id, job_hash, title, status, created_at, updated_at) values (?,?,?,?,?,?)",
         (uid, "h3", "x", "hacked", db.now_iso(), db.now_iso())),                                           # status CHECK
    ]:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(stmt, args)
        conn.rollback()
    client_pii.delete(f"/resume-profiles/{pid}")  # job history survives, link nulled; versions cascade
    assert conn.execute("select matched_profile_id from jobs where job_hash='h1'").fetchone()[0] is None
    assert conn.execute("select count(*) from resume_profile_versions").fetchone()[0] == 0
    conn.execute("delete from users")
    conn.commit()
    for t in ("sessions", "pii_vault", "resume_profiles", "jobs"):
        assert conn.execute(f"select count(*) from {t}").fetchone()[0] == 0, t
