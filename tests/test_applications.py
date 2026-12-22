import copy
import json
import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend import database as db
from backend.security import hash_password
from backend.services.job_ranker import WEIGHTS, rank_job, required_years
from backend.services.resume_tips import resume_tips
from jobrows import insert_job
from pdfs import make_pdf
from samples import FULL_STACK
from test_upload import FILENAME, up

TODAY = date.today().isoformat()


def new_job(settings, pid, **kw):
    conn = db.connect(settings.db_path)
    uid = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()["id"]
    n = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    fields = dict(job_hash=f"h{n}", job_url=f"https://www.linkedin.com/jobs/view/{n}", title=f"ML Intern {n}", status="matched",
                  match_status="matched", match_score=88, matched_profile_id=pid, date_posted=TODAY, location="Chennai")
    fields.update(kw)
    insert_job(conn, uid, **fields)
    job_id = conn.execute("SELECT MAX(id) FROM jobs").fetchone()[0]
    conn.close()
    return job_id


@pytest.fixture
def ready(client_pii, settings):
    """A confirmed, uploaded resume + one matched job. Returns (client, settings, profile_id, job_id, pdf_bytes)."""
    pdf = make_pdf()
    r = up(client_pii, pdf)
    assert r.status_code == 201, r.text
    pid, vno = r.json()["profile_id"], r.json()["version_no"]
    assert client_pii.post(f"/resume-profiles/{pid}/versions/{vno}/activate").status_code == 200
    return client_pii, settings, pid, new_job(settings, pid), pdf


# ---- the original resume ------------------------------------------------------------------------------------
def test_original_is_stored_encrypted_and_returned_byte_for_byte_after_approval(ready):
    c, settings, pid, job_id, pdf = ready
    conn = sqlite3.connect(settings.db_path)
    blob = conn.execute("SELECT pdf_enc FROM resume_originals").fetchone()[0]
    assert b"%PDF" not in blob and b"Asha" not in blob and len(conn.execute("SELECT * FROM resume_originals").fetchall()) == 1
    assert FILENAME.encode() not in blob and not any(FILENAME in str(r) for r in conn.execute("SELECT * FROM resume_profile_versions"))

    assert c.get(f"/applications/{job_id}/resume").status_code == 409           # not before you decide
    assert c.post(f"/applications/{job_id}/approve").status_code == 200
    got = c.get(f"/applications/{job_id}/resume")
    assert got.status_code == 200 and got.content == pdf                         # exactly what you uploaded
    assert got.headers["content-type"] == "application/pdf" and got.headers["cache-control"] == "no-store"
    assert got.headers["x-content-sha256"] == db.get_active_version(db.connect(settings.db_path), 1, pid)["source_sha256"]


def test_a_resume_with_no_stored_upload_says_so_instead_of_inventing_one(client_pii, settings):
    created = client_pii.post("/resume-profiles", json={"track_tag": "full_stack", "label": "FS", "parsed_json": FULL_STACK})
    pid = created.json()["id"]
    assert client_pii.post(f"/resume-profiles/{pid}/versions/1/activate").status_code == 200
    job_id = new_job(settings, pid, track_tag="full_stack")
    assert client_pii.post(f"/applications/{job_id}/approve").status_code == 200
    info = client_pii.get(f"/applications/{job_id}").json()["resume"]
    assert info["original_available"] is False and info["download_available"] is False
    assert client_pii.get(f"/applications/{job_id}/resume").status_code == 404


def test_uploading_the_same_file_again_attaches_it_to_a_version_that_had_none(ready):
    c, settings, pid, job_id, pdf = ready
    conn = sqlite3.connect(settings.db_path)
    conn.execute("DELETE FROM resume_originals")
    conn.commit()
    assert c.post(f"/applications/{job_id}/approve").status_code == 200
    assert c.get(f"/applications/{job_id}/resume").status_code == 404
    again = up(c, pdf, profile_id=pid)
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert c.get(f"/applications/{job_id}/resume").content == pdf


# ---- decisions are the user's, and only the user's ----------------------------------------------------------
def test_decision_flow_and_invalid_moves(ready):
    c, _, _, job_id, _ = ready
    post = lambda action: c.post(f"/applications/{job_id}/{action}")   # noqa: E731
    assert post("applied").status_code == 409                          # cannot skip approval
    assert post("reopen").status_code == 409
    assert post("approve").json() == {"job_id": job_id, "status": "approved"}
    assert post("approve").status_code == 409
    assert c.get(f"/applications/{job_id}").json()["next_actions"] == ["download_resume", "mark_applied", "reopen"]
    assert post("applied").json()["status"] == "submitted"
    assert post("reject").status_code == 409 and post("reopen").status_code == 409   # applied is final
    assert c.get(f"/applications/{job_id}/resume").status_code == 200                # still downloadable


def test_reject_and_reopen(ready):
    c, _, _, job_id, _ = ready
    assert c.post(f"/applications/{job_id}/reject").json()["status"] == "rejected"
    assert c.get(f"/applications/{job_id}/resume").status_code == 409
    assert c.post(f"/applications/{job_id}/reopen").json()["status"] == "matched"


def test_jobs_below_the_threshold_cannot_be_decided(ready):
    c, settings, pid, _, _ = ready
    low = new_job(settings, pid, status="discovered", match_score=60)
    for action in ("approve", "reject", "applied", "reopen"):
        assert c.post(f"/applications/{low}/{action}").status_code == 409


def test_other_users_see_nothing_and_decide_nothing(ready, app, settings):
    c, _, _, job_id, _ = ready
    c.post(f"/applications/{job_id}/approve")
    db.create_user(db.connect(settings.db_path), "bob", hash_password("bobs-long-password"), "01/01/2000")
    other = TestClient(app)
    assert other.post("/auth/login", json={"username": "bob", "password": "bobs-long-password"}).status_code == 200
    assert other.get("/applications/queue").json() == []
    for method, tail in (("get", ""), ("get", "/resume"), ("post", "/approve"), ("post", "/reject"), ("post", "/applied"), ("post", "/reopen")):
        assert getattr(other, method)(f"/applications/{job_id}{tail}").status_code == 404
    assert TestClient(app).get(f"/applications/{job_id}/resume").status_code == 401


def test_nothing_in_the_flow_ever_changes_the_resume(ready):
    c, settings, pid, job_id, pdf = ready

    def snapshot():
        conn = sqlite3.connect(settings.db_path)
        return (conn.execute("SELECT * FROM resume_profile_versions ORDER BY id").fetchall(),
                conn.execute("SELECT * FROM resume_profiles ORDER BY id").fetchall(),
                conn.execute("SELECT * FROM resume_originals ORDER BY version_id").fetchall())

    before = snapshot()
    c.get("/applications/queue")
    c.get(f"/applications/{job_id}")
    c.post(f"/applications/{job_id}/approve")
    c.get(f"/applications/{job_id}/resume")
    c.post(f"/applications/{job_id}/applied")
    assert snapshot() == before


def test_there_is_no_endpoint_that_submits_anything(app):
    spec = app.openapi()["paths"]
    assert not [p for p in spec if "submit" in p.lower()]
    applications_post = sorted(p for p, methods in spec.items() if p.startswith("/applications") and "post" in methods)
    assert applications_post == ["/applications/{job_id}/applied", "/applications/{job_id}/approve",
                                 "/applications/{job_id}/reject", "/applications/{job_id}/reopen"]


# ---- review page --------------------------------------------------------------------------------------------
def test_review_shows_links_resume_evidence_and_advice(ready):
    c, settings, pid, job_id, _ = ready
    body = c.get(f"/applications/{job_id}").json()
    assert body["apply"]["posting_url"] == body["job"]["job_url"] and body["apply"]["posting_url"].startswith("https://www.linkedin.com/jobs/view/")
    assert body["apply"]["company_url"] is None and body["apply"]["site"] == "indeed"
    assert body["resume"] == {"profile_id": pid, "label": "AI/ML base", "track_tag": "ai_ml", "version_no": 1,
                              "original_available": True, "download_available": False}
    assert body["next_actions"] == ["approve", "reject"] and body["job"]["status"] == "matched"
    kinds = {t["kind"] for t in body["tips"]}
    assert "format" in kinds and all(t["scope"] in ("this_job", "general") for t in body["tips"])


def test_only_web_links_are_ever_returned(ready):
    c, settings, pid, _, _ = ready
    bad = new_job(settings, pid, job_url="javascript:alert(1)", company_url="data:text/html,x")
    body = c.get(f"/applications/{bad}").json()
    assert body["apply"]["posting_url"] is None and body["apply"]["company_url"] is None
    assert [q for q in c.get("/applications/queue").json() if q["job_id"] == bad][0]["apply_url"] is None


# ---- ranking ------------------------------------------------------------------------------------------------
def test_queue_is_ordered_by_rank_and_explains_itself(ready):
    c, settings, pid, first, _ = ready
    stale = new_job(settings, pid, match_score=90, date_posted=(date.today() - timedelta(days=40)).isoformat(), trust_score=3,
                    description="5+ years of experience required")
    fresh_fit = new_job(settings, pid, match_score=80, description="Freshers welcome. Python.")
    queue = c.get("/applications/queue").json()
    ids = [q["job_id"] for q in queue]
    assert ids.index(fresh_fit) < ids.index(stale)                       # fresher + newer + trusted beats a higher raw match
    top = queue[0]
    assert set(top["rank_factors"]) == set(WEIGHTS) and top["rank_score"] == round(sum(f["points"] for f in top["rank_factors"].values()))
    assert [q["rank_score"] for q in queue] == sorted((q["rank_score"] for q in queue), reverse=True)
    senior = c.get("/applications/queue", params={"max_experience_years": 6}).json()
    stale_after = next(q for q in senior if q["job_id"] == stale)
    assert stale_after["rank_factors"]["experience"]["value"] == 1.0
    assert c.get("/applications/queue", params={"max_experience_years": 99}).status_code == 422


def test_queue_only_lists_jobs_waiting_for_a_decision_unless_asked(ready):
    c, _, _, job_id, _ = ready
    c.post(f"/applications/{job_id}/approve")
    assert c.get("/applications/queue").json() == []
    assert [q["job_id"] for q in c.get("/applications/queue", params={"status": "approved"}).json()] == [job_id]


def job(**kw):
    base = dict(title="ML Intern", description=None, match_score=80, trust_score=4, salary_monthly_max=None, date_posted=TODAY,
                work_mode="onsite", location="Chennai, Tamil Nadu")
    base.update(kw)
    return base


@pytest.mark.parametrize("text,expected", [
    ("2+ years of experience in Python", 2.0), ("Freshers welcome", 0.0), ("Entry-level role", 0.0),
    ("minimum 3-5 yrs experience", 3.0), ("We have 10 years in business", None), ("experience: 1 year", 1.0), (None, None), ("", None)])
def test_required_years(text, expected):
    assert required_years(text) == expected


def test_rank_factors():
    profile = {"min_stipend_monthly": 20000, "location": "Chennai, Tamil Nadu"}
    score, f, req = rank_job(job(salary_monthly_max=25000, description="1 year of experience"), profile, 1)
    assert f["salary"].value == 1.0 and f["experience"].value == 1.0 and f["location"].value == 1.0 and req == 1.0
    assert f["freshness"].value == 1.0 and f["match"].points == 28.0 and score == round(sum(x.points for x in f.values()))
    assert rank_job(job(salary_monthly_max=10000), profile)[1]["salary"].value == 0.5
    assert rank_job(job(salary_monthly_max=None), profile)[1]["salary"].value == 0.5            # unknown salary is neutral, not a penalty
    assert rank_job(job(location="Pune"), profile)[1]["location"].value == 0.3
    assert rank_job(job(location="Pune", work_mode="remote"), profile)[1]["location"].value == 1.0
    assert rank_job(job(date_posted=None), profile)[1]["freshness"].value == 0.4
    assert rank_job(job(description="4 years experience"), profile, 1)[1]["experience"].value == 0.1
    assert sum(WEIGHTS.values()) == 100


# ---- tips (advice only) -------------------------------------------------------------------------------------
def test_tips_describe_changes_and_never_make_them():
    profile = copy.deepcopy(FULL_STACK)
    profile["skills"]["backend"] = ["nodejs", "ML"]
    profile["experience"][0]["bullets"] = ["Built a javascript dashboard"]
    original = copy.deepcopy(profile)
    tips = resume_tips(profile, "Intern", "Node.js, JavaScript, Kubernetes, Machine Learning.", ["gRPC"])
    assert profile == original
    text = " | ".join(t["text"] for t in tips)
    assert 'asks for "Kubernetes"' in text and 'asks for "gRPC"' in text and "only if it is true" in text
    assert 'writes "nodejs"; the post writes "Node.js"' in text
    assert 'writes "ML"; the post says "Machine Learning"' in text
    assert '"JavaScript"' in text
    assert {t["kind"] for t in tips} >= {"keywords", "wording", "format"}


def test_style_tips_look_at_the_resume_itself():
    p = copy.deepcopy(FULL_STACK)
    p.pop("summary", None)
    p["experience"][0]["bullets"] = ["x" * 230, "Did a thing", "Did another thing"]
    p["experience"].append({"role": "Volunteer", "organization": "NGO", "bullets": []})
    p["skills"] = {"languages": ["Python"]}
    text = " | ".join(t["text"] for t in resume_tips(p, "Dev", "Python", []))
    assert "no summary" in text and "over 220 characters" in text and "no numbers" in text and "no bullets" in text and "skills section is short" in text
