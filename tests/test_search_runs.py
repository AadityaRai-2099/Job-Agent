import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from backend import database as db
from backend.main import create_app
from backend.security import hash_password
from conftest import PII, make_settings
from jobrows import FakeScraper, good_row, insert_job, scam_row
from test_search_api import PROFILE


def build(tmp_path, scraper, background=False, llm=None, **settings_kw):
    settings = make_settings(tmp_path, **settings_kw)
    app = create_app(settings, llm=llm, scraper=scraper, background_runs=background)
    c = TestClient(app)
    assert c.post("/auth/register", json={"username": "asha", "password": "correct-horse-battery",
                                         "date_of_birth": "01/01/2000"}).status_code == 201
    return c, settings, app


def new_profile(c, **kw):
    r = c.post("/search/profiles", json={**PROFILE, "min_stipend_monthly": None, "work_modes": ["remote", "hybrid", "onsite"], **kw})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def run(c, pid):
    r = c.post(f"/search/profiles/{pid}/runs")
    assert r.status_code == 202, r.text
    return r.json()


def all_jobs(c, **params):
    return c.get("/jobs", params={"limit": 100, **params}).json()


# ---- the 50 cap ---------------------------------------------------------------------------------------------------
def test_total_cap_is_exactly_50_balanced_across_sites(tmp_path):
    fake = FakeScraper(available=100)
    c, _, _ = build(tmp_path, fake)
    out = run(c, new_profile(c))
    assert out["status"] == "completed" and out["stored_count"] == 50
    jobs = all_jobs(c)
    assert jobs["total"] == 50
    per_site = {s: sum(j["site"] == s for j in jobs["items"]) for s in ("linkedin", "indeed", "naukri")}
    assert max(per_site.values()) - min(per_site.values()) <= 1, per_site
    assert out["audit"]["counts"]["cap"] == 50 and out["audit"]["counts"]["eligible"] >= 50


def test_cap_is_configurable_but_never_exceeded(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(available=100), max_jobs_per_run=12)
    assert run(c, new_profile(c))["stored_count"] == 12


# ---- suspicious jobs are discarded and replaced -----------------------------------------------------------------------
def test_suspicious_jobs_are_discarded_and_replaced_by_later_candidates(tmp_path):
    fake = FakeScraper(make_row=lambda site, i: scam_row(i, site) if i < 60 else good_row(i, site), available={"indeed": 200})
    fake.make_row = lambda site, i: scam_row(i, site) if i < 60 else good_row(i, site)
    c, _, _ = build(tmp_path, fake)
    out = run(c, new_profile(c, sites=["indeed"], search_terms=["ml intern"]))
    counts = out["audit"]["counts"]
    assert counts["suspicious"] == 60 and counts["rounds"] == 2 and out["stored_count"] == 50
    assert [call[1]["offset"] for call in fake.calls] == [0, 100]          # a second page was fetched to find replacements
    items = all_jobs(c)["items"]
    assert len(items) == 50 and all(j["trust_score"] >= 3 for j in items)
    assert out["audit"]["rejection_reasons"]["fee.registration"] == 60


def test_all_suspicious_stores_nothing(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(make_row=lambda site, i: scam_row(i, site), available=100))
    out = run(c, new_profile(c))
    assert out["stored_count"] == 0 and out["status"] == "completed" and out["audit"]["counts"]["suspicious"] > 0
    assert all_jobs(c)["total"] == 0


def test_stored_jobs_carry_score_checks_and_flags(tmp_path):
    rows = {0: good_row(0), 1: good_row(1, description=good_row(1)["description"] + " Urgent hiring. WhatsApp us."), 2: scam_row(2)}
    c, _, _ = build(tmp_path, FakeScraper(make_row=lambda s, i: rows[i], available={"indeed": 3}))
    out = run(c, new_profile(c, sites=["indeed"], search_terms=["ml intern"]))
    by_title = {j["title"]: j for j in all_jobs(c)["items"]}
    assert out["stored_count"] == 2 and "Easy Data Entry 2" not in by_title
    best, softer = by_title["ML Intern 0"], by_title["ML Intern 1"]
    assert best["trust_score"] == 5 and best["trust_pct"] == 100 and best["risk_flags"] == [] and all(best["trust_checks"].values())
    assert softer["trust_score"] == 3 and softer["trust_pct"] == 60
    assert {"pressure.urgent", "contact.whatsapp"} <= set(softer["risk_flags"])
    assert [j["title"] for j in all_jobs(c, sort="trust")["items"]] == ["ML Intern 0", "ML Intern 1"]
    assert len(all_jobs(c, min_trust=4)["items"]) == 1


# ---- site failures --------------------------------------------------------------------------------------------------
def test_one_blocked_site_gives_partial_run(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(available=100, errors={"linkedin": "blocked_or_throttled"}))
    out = run(c, new_profile(c))
    assert out["status"] == "partial" and out["stored_count"] == 50
    assert out["site_results"]["linkedin|machine learning intern"]["error"] == "blocked_or_throttled"
    assert {j["site"] for j in all_jobs(c)["items"]} == {"indeed", "naukri"}      # the other sites backfilled the cap


def test_all_sites_failing_marks_run_failed(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(errors={s: "timeout" for s in ("linkedin", "indeed", "naukri")}))
    out = run(c, new_profile(c))
    assert out["status"] == "failed" and out["stored_count"] == 0 and out["finished_at"]


def test_scraper_crash_is_contained(tmp_path):
    def boom(site, params):
        raise RuntimeError("secret internal detail: https://x.example?token=abc")
    c, _, _ = build(tmp_path, boom)
    out = run(c, new_profile(c))
    assert out["status"] == "failed" and "token=abc" not in json.dumps(out)


# ---- cooldown / concurrency -------------------------------------------------------------------------------------------
def test_cooldown_blocks_rapid_reruns(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(available=5), scrape_cooldown_seconds=600)
    pid = new_profile(c)
    run(c, pid)
    r = c.post(f"/search/profiles/{pid}/runs")
    assert r.status_code == 429 and 0 < int(r.headers["retry-after"]) <= 600


def test_only_one_run_in_progress_per_user(tmp_path):
    c, settings, _ = build(tmp_path, FakeScraper(available=5))
    pid = new_profile(c)
    conn = db.connect(settings.db_path)
    assert db.start_run(conn, 1, pid, "ai_ml", "{}", 0)[0] == "ok"       # a run is "in progress"
    assert c.post(f"/search/profiles/{pid}/runs").status_code == 409


def test_background_thread_mode_completes(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(available=10), background=True)
    out = run(c, new_profile(c))
    for _ in range(100):
        out = c.get(f"/search/runs/{out['id']}").json()
        if out["status"] != "running":
            break
        time.sleep(0.05)
    assert out["status"] == "completed" and out["stored_count"] == 30


# ---- re-runs / dedup --------------------------------------------------------------------------------------------------
def test_rerun_does_not_duplicate_known_jobs(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(available=10))
    pid = new_profile(c)
    assert run(c, pid)["stored_count"] == 30
    second = run(c, pid)
    assert second["stored_count"] == 0 and second["audit"]["counts"]["already_known"] == 30 and all_jobs(c)["total"] == 30


def test_same_job_on_two_sites_is_stored_once_keeping_the_richer_copy(tmp_path):
    def rows(site, i):
        return good_row(1, site, **({"min_amount": None, "max_amount": None} if site == "indeed" else {}))
    c, _, _ = build(tmp_path, FakeScraper(make_row=rows, available={"indeed": 1, "naukri": 1}))
    out = run(c, new_profile(c, sites=["indeed", "naukri"], search_terms=["ml intern"]))
    items = all_jobs(c)["items"]
    assert out["stored_count"] == 1 and items[0]["site"] == "naukri" and items[0]["salary_monthly_max"] == 25000.0


# ---- filters from the form ---------------------------------------------------------------------------------------------
def test_stipend_and_work_mode_filters_applied_unknowns_kept(tmp_path):
    def rows(site, i):
        if i == 0:
            return good_row(0, site, min_amount=5000, max_amount=8000)                      # below stipend -> dropped
        if i == 1:
            return good_row(1, site, min_amount=None, max_amount=None, interval=None)        # unknown salary -> kept
        if i == 2:
            return good_row(2, site, description=good_row(2)["description"] + " On-site only.")  # onsite -> dropped
        return good_row(3, site, is_remote=True)                                              # remote -> kept
    fake = FakeScraper(make_row=rows, available={"indeed": 4})
    c, _, _ = build(tmp_path, fake)
    out = run(c, new_profile(c, sites=["indeed"], search_terms=["ml intern"], min_stipend_monthly=15000, work_modes=["remote"]))
    assert fake.calls[0][1]["is_remote"] is True                      # remote-only searches ask the site for remote jobs
    assert sorted(j["title"] for j in all_jobs(c)["items"]) == ["ML Intern 1", "ML Intern 3"]
    cnt = out["audit"]["counts"]
    assert cnt["below_min_stipend"] == 1 and cnt["work_mode_mismatch"] == 1
    assert {j["work_mode"] for j in all_jobs(c)["items"]} == {"unknown", "remote"}


def test_has_salary_filter_and_salary_sort(tmp_path):
    def rows(site, i):
        return good_row(i, site, min_amount=10000 * (i + 1), max_amount=10000 * (i + 1)) if i < 2 else good_row(i, site, min_amount=None, max_amount=None)
    c, _, _ = build(tmp_path, FakeScraper(make_row=rows, available={"indeed": 4}))
    run(c, new_profile(c, sites=["indeed"], search_terms=["ml intern"]))
    assert all_jobs(c, has_salary=True)["total"] == 2 and all_jobs(c, has_salary=False)["total"] == 2
    top = all_jobs(c, sort="salary")["items"]
    assert [j["salary_monthly_max"] for j in top[:2]] == [20000.0, 10000.0] and top[2]["salary_monthly_max"] is None


# ---- hygiene: no PII out, no contacts in, no content in audit -----------------------------------------------------------
def test_nothing_personal_is_sent_to_job_sites(tmp_path):
    fake = FakeScraper(available=5)
    c, _, _ = build(tmp_path, fake)
    assert c.put("/profile/pii", json=PII).status_code == 200
    run(c, new_profile(c))
    sent = json.dumps(fake.calls).lower()
    assert fake.calls and all(s not in sent for s in ("asha", "verma", "example.com", "98765", "linkedin.com/in", "github"))


def test_stored_descriptions_have_no_html_or_recruiter_contacts(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(available=3))
    run(c, new_profile(c))
    item = all_jobs(c)["items"][0]
    d = c.get(f"/jobs/{item['id']}").json()["description"]
    assert "computer vision" in d and "<" not in d and "@" not in d and "98765" not in d


def test_run_audit_holds_counts_not_content(tmp_path):
    c, settings, _ = build(tmp_path, FakeScraper(available=5))
    run(c, new_profile(c))
    raw = json.dumps(sqlite3.connect(settings.db_path).execute("select audit, site_results, params from search_runs").fetchall())
    for secret in ("ML Intern", "Acme", "computer vision", "jobs.example.org", "hr@"):
        assert secret not in raw


# ---- track isolation ("never confuse one job type with another") --------------------------------------------------------
def test_jobs_are_stored_per_track_and_never_mixed(tmp_path):
    c, settings, _ = build(tmp_path, FakeScraper(available=10))
    ai = new_profile(c, track_tag="ai_ml", label="AI")
    web = new_profile(c, track_tag="frontend_web", label="Web", search_terms=["frontend intern"])
    sec = new_profile(c, track_tag="cybersecurity", label="Sec", search_terms=["security intern"])
    for pid in (ai, web, sec):
        assert run(c, pid)["stored_count"] == 30                     # the identical postings are stored once PER track
    assert all_jobs(c)["total"] == 90
    for track in ("ai_ml", "frontend_web", "cybersecurity"):
        items = all_jobs(c, track_tag=track)["items"]
        assert len(items) == 30 and {j["track_tag"] for j in items} == {track}
    assert {r["track_tag"]: r["total"] for r in c.get("/jobs/stats").json()} == {"ai_ml": 30, "frontend_web": 30, "cybersecurity": 30}
    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("select count(distinct job_hash) from jobs").fetchone()[0] == 30
    assert conn.execute("select count(*) from jobs j join search_profiles s on s.id=j.search_profile_id where s.track_tag != j.track_tag").fetchone()[0] == 0
    assert conn.execute("select count(*) from jobs j join search_runs r on r.id=j.run_id where r.track_tag != j.track_tag").fetchone()[0] == 0


def test_database_refuses_cross_track_links(tmp_path):
    c, settings, _ = build(tmp_path, FakeScraper(available=2))
    c.put("/profile/pii", json=PII)
    ai_search = new_profile(c, track_tag="ai_ml")
    run(c, ai_search)
    web_resume = c.post("/resume-profiles", json={"track_tag": "frontend_web", "label": "W", "parsed_json": {"summary": "Frontend dev."}}).json()["id"]
    ai_resume = c.post("/resume-profiles", json={"track_tag": "ai_ml", "label": "A", "parsed_json": {"summary": "ML student."}}).json()["id"]
    conn = db.connect(settings.db_path)
    job_id = conn.execute("select id from jobs limit 1").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError):                       # an AI job can never point at a web resume
        conn.execute("update jobs set matched_profile_id = ? where id = ?", (web_resume, job_id))
    conn.rollback()
    conn.execute("update jobs set matched_profile_id = ? where id = ?", (ai_resume, job_id))
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):                       # ...and its track can't be flipped afterwards
        conn.execute("update jobs set track_tag = 'frontend_web' where id = ?", (job_id,))
    conn.rollback()
    with pytest.raises(sqlite3.IntegrityError):                       # a job can't claim a search profile of another track
        insert_job(conn, 1, track_tag="frontend_web", job_hash="zz", search_profile_id=ai_search)
    conn.rollback()


def test_search_matches_only_initial_twenty_then_waits_for_confirmation(tmp_path):
    class MatcherLLM:
        """Odd-numbered calls score 88 (clears the 75 threshold); even-numbered calls score 60 (does not)."""

        def __init__(self):
            self.calls = 0

        def generate_json(self, system, user):
            self.calls += 1
            payload = json.loads(user.split("Input JSON data:\n", 1)[1])
            source = next(s for s in payload["resumes"] if not s["is_primary_track"])
            fact = next(f for f in source["facts"] if f["text"] == "PyTorch")
            return json.dumps({"fit_score": 88 if self.calls % 2 else 60, "evidence": [
                {"fact_id": fact["fact_id"], "job_requirement": "pytorch", "match_type": "direct"}
            ]})

    llm = MatcherLLM()
    c, _, _ = build(tmp_path, FakeScraper(available=25), llm=llm)
    assert c.put("/profile/pii", json=PII).status_code == 200

    def add_resume(track, label, parsed_json):
        created = c.post("/resume-profiles", json={"track_tag": track, "label": label, "parsed_json": parsed_json})
        assert created.status_code == 201, created.text
        profile_id = created.json()["id"]
        activated = c.post(f"/resume-profiles/{profile_id}/versions/1/activate")
        assert activated.status_code == 200, activated.text
        return profile_id

    primary_id = add_resume("ai_ml", "AI/ML", {"skills": {"languages": ["Python"]}})
    other_id = add_resume("cybersecurity", "Security", {"skills": {"security_tools": ["PyTorch"]}})
    run_out = run(c, new_profile(c, search_terms=["ml intern"], sites=["indeed"]))

    assert llm.calls == 20
    assert run_out["audit"]["matching"] == {
        "attempted": 20, "matched": 10, "below_threshold": 10, "failed": 0, "remaining": 5, "batch_size": 20,
        "threshold": 75, "awaiting_confirmation": True,
    }
    jobs = all_jobs(c, run_id=run_out["id"])["items"]
    scored = [j for j in jobs if j["match_status"] == "matched"]          # match_status 'matched' = scoring done
    pending = [j for j in jobs if j["match_status"] == "pending"]
    assert len(scored) == 20 and len(pending) == 5
    assert all(j["matched_profile_id"] == primary_id for j in scored)
    qualified = [j for j in scored if j["status"] == "matched"]           # lifecycle 'matched' = score >= threshold
    assert len(qualified) == 10 and all(j["match_score"] >= 75 for j in qualified)
    assert all(j["status"] == "discovered" and j["match_score"] < 75 for j in scored if j not in qualified)
    assert all(j["status"] == "discovered" for j in pending)
    detail = c.get(f"/jobs/{scored[0]['id']}").json()
    assert detail["match_evidence"]["evidence"][0]["source_profile_id"] == other_id
    assert detail["match_evidence"]["evidence"][0]["source_track_tag"] == "cybersecurity"

    next_batch = c.post(f"/search/runs/{run_out['id']}/match-next")
    assert next_batch.status_code == 200, next_batch.text
    assert next_batch.json() == {
        "search_run_id": run_out["id"], "attempted": 5, "matched": 3, "below_threshold": 2, "failed": 0,
        "remaining": 0, "awaiting_confirmation": False,
    }
    assert llm.calls == 25
    assert c.post(f"/search/runs/{run_out['id']}/match-next").status_code == 409
    assert len(all_jobs(c, run_id=run_out["id"], status="matched")["items"]) == 13


def test_deleting_a_search_profile_keeps_its_jobs_and_tracks(tmp_path):
    c, _, _ = build(tmp_path, FakeScraper(available=3))
    pid = new_profile(c)
    run(c, pid)
    c.delete(f"/search/profiles/{pid}")
    items = all_jobs(c)["items"]
    assert len(items) == 9 and {j["track_tag"] for j in items} == {"ai_ml"}


# ---- jobs API -------------------------------------------------------------------------------------------------------
def test_jobs_listing_pagination_detail_and_isolation(tmp_path):
    c, settings, app = build(tmp_path, FakeScraper(available=20))
    run(c, new_profile(c))
    page1 = c.get("/jobs", params={"limit": 25}).json()
    page2 = c.get("/jobs", params={"limit": 25, "offset": 25}).json()
    assert page1["total"] == 50 == page1["total"] and len(page1["items"]) == 25 and len(page2["items"]) == 25
    assert not {j["id"] for j in page1["items"]} & {j["id"] for j in page2["items"]}
    assert "description" not in page1["items"][0] and "description" in c.get(f"/jobs/{page1['items'][0]['id']}").json()
    assert c.get("/jobs", params={"limit": 500}).status_code == 422 and c.get("/jobs", params={"sort": "x; drop"}).status_code == 422
    conn = db.connect(settings.db_path)
    db.create_user(conn, "mallory", hash_password("mallory-long-password"), "01/01/2000")
    other = TestClient(app)
    other.post("/auth/login", json={"username": "mallory", "password": "mallory-long-password"})
    assert other.get("/jobs").json()["total"] == 0 and other.get(f"/jobs/{page1['items'][0]['id']}").status_code == 404
    assert other.get(f"/search/runs/{page1['items'][0]['run_id']}").status_code == 404
