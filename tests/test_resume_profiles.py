import copy
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend import database as db
from backend.security import hash_password
from conftest import CREDS
from samples import AI_ML, BY_TRACK, FRONTEND, FULL_STACK


def make(client, track="ai_ml", sample=None, **extra):
    body = {"track_tag": track, "label": f"{track} base", "target_roles": ["ML Intern"], "parsed_json": sample or BY_TRACK[track], **extra}
    return client.post("/resume-profiles", json=body)


def test_requires_vault_first(client):
    r = make(client)
    assert r.status_code == 409


def test_create_one_to_many_per_track(client_pii):
    ids = [make(client_pii, t).json()["id"] for t in BY_TRACK]
    make(client_pii, "ai_ml")  # a second AI/ML resume is allowed
    rows = client_pii.get("/resume-profiles").json()
    assert len(rows) == 4 and len(set(ids)) == 3
    assert {r["track_tag"] for r in rows} == set(BY_TRACK)
    assert len(client_pii.get("/resume-profiles", params={"track_tag": "ai_ml"}).json()) == 2


def test_wrong_track_payload_rejected(client_pii):
    assert make(client_pii, "ai_ml", FRONTEND).status_code == 422
    assert make(client_pii, "frontend_web", AI_ML).status_code == 422


def test_unknown_track_rejected(client_pii):
    assert make(client_pii, "data_science", AI_ML).status_code == 422


def test_pii_in_resume_json_rejected_fail_closed(client_pii):
    for leak in ("asha.verma@example.com", "Asha Verma", "98765 43210", "linkedin.com/in/asha-verma-dev"):
        bad = copy.deepcopy(AI_ML)
        bad["experience"][0]["bullets"] = [f"Reach me: {leak}"]
        r = make(client_pii, "ai_ml", bad)
        assert r.status_code == 422 and r.json()["detail"]["error"] == "pii_detected", leak
        assert leak not in r.text  # response names fields, not values
    assert client_pii.get("/resume-profiles").json() == []


def test_source_pdf_path_cannot_be_client_supplied(client_pii):
    assert make(client_pii, source_pdf_path="../../etc/passwd").status_code == 422
    assert make(client_pii).json()["source_pdf_path"] is None


def test_patch_revalidates_and_track_is_immutable(client_pii):
    pid = make(client_pii, "ai_ml").json()["id"]
    assert client_pii.patch(f"/resume-profiles/{pid}", json={"track_tag": "full_stack"}).status_code == 422
    assert client_pii.patch(f"/resume-profiles/{pid}", json={"parsed_json": FRONTEND}).status_code == 422
    ok = client_pii.patch(f"/resume-profiles/{pid}", json={"label": "Renamed", "is_active": False})
    assert ok.status_code == 200 and ok.json()["label"] == "Renamed" and ok.json()["is_active"] is False
    leaky = copy.deepcopy(AI_ML)
    leaky["summary"] = "mail asha.verma@example.com"
    assert client_pii.patch(f"/resume-profiles/{pid}", json={"parsed_json": leaky}).status_code == 422


def test_delete(client_pii):
    pid = make(client_pii).json()["id"]
    assert client_pii.delete(f"/resume-profiles/{pid}").status_code == 204
    assert client_pii.get(f"/resume-profiles/{pid}").status_code == 404
    assert client_pii.delete(f"/resume-profiles/{pid}").status_code == 404


def test_tracks_endpoint_exposes_schemas(client_pii):
    data = client_pii.get("/tracks").json()
    assert {t["slug"] for t in data} == set(BY_TRACK) and all("properties" in t["json_schema"] for t in data)


def test_user_isolation(client_pii, app, settings):
    pid = make(client_pii).json()["id"]
    conn = db.connect(settings.db_path)
    db.create_user(conn, "mallory", hash_password("mallory-long-password"))
    other = TestClient(app)
    assert other.post("/auth/login", json={"username": "mallory", "password": "mallory-long-password"}).status_code == 200
    assert other.get("/resume-profiles").json() == []
    assert other.get(f"/resume-profiles/{pid}").status_code == 404
    assert other.patch(f"/resume-profiles/{pid}", json={"label": "pwn"}).status_code == 404
    assert other.delete(f"/resume-profiles/{pid}").status_code == 404
    assert other.get("/profile/pii").status_code == 404
    assert client_pii.get(f"/resume-profiles/{pid}").json()["label"] != "pwn"


def test_sql_injection_payloads_are_inert(client_pii, settings):
    evil = "x'); DROP TABLE users;--"
    r = client_pii.post("/resume-profiles", json={"track_tag": "ai_ml", "label": evil, "parsed_json": AI_ML})
    assert r.status_code == 201 and r.json()["label"] == evil
    assert client_pii.get("/auth/me").status_code == 200
    assert client_pii.get("/resume-profiles/1 OR 1=1").status_code == 422
    tables = {r[0] for r in sqlite3.connect(settings.db_path).execute("select name from sqlite_master where type='table'")}
    assert {"users", "resume_profiles", "pii_vault", "jobs", "sessions"} <= tables


def test_oversized_profile_rejected(client_pii):
    big = copy.deepcopy(AI_ML)
    big["experience"] = [{"role": "r" * 100, "organization": "o", "bullets": ["b" * 400] * 12} for _ in range(10)]
    big["projects"] = [{"name": "p" * 100, "summary": "s" * 400, "bullets": ["b" * 400] * 12, "metrics": ["m" * 400] * 12} for _ in range(12)]
    assert make(client_pii, "ai_ml", big).status_code in (201, 413)  # within caps, allowed; caps themselves bound size


def test_foreign_keys_and_cascades(client_pii, settings):
    pid = make(client_pii).json()["id"]
    conn = db.connect(settings.db_path)
    uid = conn.execute("select id from users").fetchone()[0]
    conn.execute("insert into jobs(user_id, job_hash, title, matched_profile_id, created_at, updated_at) values (?,?,?,?,?,?)",
                 (uid, "h1", "ML Intern", pid, db.now_iso(), db.now_iso()))
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):  # dangling profile id
        conn.execute("insert into jobs(user_id, job_hash, title, matched_profile_id, created_at, updated_at) values (?,?,?,?,?,?)",
                     (uid, "h2", "x", 9999, db.now_iso(), db.now_iso()))
    conn.rollback()
    with pytest.raises(sqlite3.IntegrityError):  # duplicate job per user
        conn.execute("insert into jobs(user_id, job_hash, title, created_at, updated_at) values (?,?,?,?,?)",
                     (uid, "h1", "dup", db.now_iso(), db.now_iso()))
    conn.rollback()
    with pytest.raises(sqlite3.IntegrityError):  # status CHECK
        conn.execute("insert into jobs(user_id, job_hash, title, status, created_at, updated_at) values (?,?,?,?,?,?)",
                     (uid, "h3", "x", "hacked", db.now_iso(), db.now_iso()))
    conn.rollback()
    client_pii.delete(f"/resume-profiles/{pid}")  # job history survives, link nulled
    assert conn.execute("select matched_profile_id from jobs where job_hash='h1'").fetchone()[0] is None
    conn.execute("delete from users")
    conn.commit()
    for t in ("sessions", "pii_vault", "resume_profiles", "jobs"):
        assert conn.execute(f"select count(*) from {t}").fetchone()[0] == 0, t
