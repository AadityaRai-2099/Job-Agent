import pytest
from fastapi.testclient import TestClient

from backend import database as db
from backend.schemas import SITE_CATALOG
from backend.security import hash_password

PROFILE = {"track_tag": "ai_ml", "label": "AI/ML internships", "search_terms": ["machine learning intern", "data science intern"],
           "job_type": "internship", "location": "Chennai", "country": "india", "work_modes": ["remote", "hybrid"],
           "min_stipend_monthly": 15000, "currency": "INR", "sites": ["linkedin", "naukri", "indeed"], "posted_within_days": 14}


def test_site_catalog_lists_three_enabled_and_more_coming(client):
    cat = client.get("/search/sites").json()
    assert [s["id"] for s in cat if s["enabled"]] == ["linkedin", "naukri", "indeed"] and len(cat) > 3
    assert cat == SITE_CATALOG


def test_create_read_update_delete(client):
    created = client.post("/search/profiles", json=PROFILE)
    assert created.status_code == 201
    pid = created.json()["id"]
    assert created.json()["search_terms"] == PROFILE["search_terms"] and created.json()["sites"] == PROFILE["sites"]
    assert client.get(f"/search/profiles/{pid}").json()["location"] == "Chennai"
    assert client.put(f"/search/profiles/{pid}", json={**PROFILE, "location": "Bengaluru"}).json()["location"] == "Bengaluru"
    assert len(client.get("/search/profiles", params={"track_tag": "ai_ml"}).json()) == 1
    assert client.get("/search/profiles", params={"track_tag": "full_stack"}).json() == []
    assert client.delete(f"/search/profiles/{pid}").status_code == 204
    assert client.get(f"/search/profiles/{pid}").status_code == 404


def test_defaults_applied(client):
    r = client.post("/search/profiles", json={k: PROFILE[k] for k in ("track_tag", "label", "search_terms", "job_type", "location", "sites")})
    assert r.status_code == 201
    j = r.json()
    assert j["country"] == "india" and j["work_modes"] == ["remote", "hybrid", "onsite"] and j["currency"] == "INR" and j["posted_within_days"] == 14


@pytest.mark.parametrize("track", ["ai_ml", "frontend_web", "full_stack", "cybersecurity"])
def test_every_registered_track_is_accepted(client, track):
    assert client.post("/search/profiles", json={**PROFILE, "track_tag": track}).status_code == 201


@pytest.mark.parametrize("patch", [
    {"track_tag": "underwater_basketweaving"}, {"track_tag": "AI ML"},
    {"sites": ["glassdoor"]}, {"sites": ["linkedin", "https://evil.example"]}, {"sites": []},
    {"search_terms": []}, {"search_terms": ["a", "b", "c", "d"]}, {"search_terms": ["x'; DROP TABLE jobs;--"]}, {"search_terms": ["ok term\nnewline"]},
    {"location": "Chennai; rm -rf /"}, {"location": ""}, {"country": "atlantis"}, {"job_type": "volunteer"}, {"work_modes": ["moon"]},
    {"min_stipend_monthly": -1}, {"currency": "rupees"}, {"posted_within_days": 0}, {"posted_within_days": 90}, {"label": ""},
    {"unexpected": "field"},
])
def test_invalid_profiles_rejected(client, patch):
    assert client.post("/search/profiles", json={**PROFILE, **patch}).status_code == 422


def test_duplicate_terms_and_sites_are_collapsed(client):
    j = client.post("/search/profiles", json={**PROFILE, "search_terms": ["ml intern", "ml intern"], "sites": ["indeed", "indeed"]}).json()
    assert j["search_terms"] == ["ml intern"] and j["sites"] == ["indeed"]


def test_track_cannot_be_changed_after_creation(client):
    pid = client.post("/search/profiles", json=PROFILE).json()["id"]
    assert client.put(f"/search/profiles/{pid}", json={**PROFILE, "track_tag": "full_stack"}).status_code == 422


def test_requires_auth(app):
    c = TestClient(app)
    for method, path in [("get", "/search/sites"), ("post", "/search/profiles"), ("get", "/search/profiles"), ("get", "/search/runs"),
                         ("post", "/search/profiles/1/runs"), ("post", "/search/runs/1/match-next"),
                         ("get", "/jobs"), ("get", "/jobs/1"), ("get", "/jobs/stats")]:
        assert getattr(c, method)(path).status_code == 401, path


def test_isolation_between_users(client, app, settings):
    pid = client.post("/search/profiles", json=PROFILE).json()["id"]
    conn = db.connect(settings.db_path)
    db.create_user(conn, "mallory", hash_password("mallory-long-password"), "01/01/2000")
    other = TestClient(app)
    other.post("/auth/login", json={"username": "mallory", "password": "mallory-long-password"})
    assert other.get("/search/profiles").json() == []
    for r in (other.get(f"/search/profiles/{pid}"), other.put(f"/search/profiles/{pid}", json=PROFILE),
              other.delete(f"/search/profiles/{pid}"), other.post(f"/search/profiles/{pid}/runs")):
        assert r.status_code == 404
