from datetime import date

from fastapi.testclient import TestClient

from backend import database as db
from backend.main import create_app
from backend.security import hash_password
from conftest import CREDS, make_settings


def test_health_and_security_headers(app):
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"


def test_docs_disabled_by_default(app):
    c = TestClient(app)
    assert c.get("/docs").status_code == 404 and c.get("/openapi.json").status_code == 404


def test_register_sets_hardened_cookie(app):
    r = TestClient(app).post("/auth/register", json=CREDS)
    assert r.status_code == 201
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "session=" in cookie


def test_password_never_stored_plaintext(client, settings):
    import sqlite3
    row = sqlite3.connect(settings.db_path).execute("select password_hash from users").fetchone()
    assert row[0].startswith("$argon2id$") and CREDS["password"] not in row[0]


def test_registration_closes_after_first_user(client, app):
    r = TestClient(app).post("/auth/register", json={"username": "mallory", "password": "another-long-password",
                                                       "date_of_birth": "01/01/2000"})
    assert r.status_code == 403


def test_registration_can_be_disabled(tmp_path):
    app = create_app(make_settings(tmp_path, allow_registration=False))
    assert TestClient(app).post("/auth/register", json=CREDS).status_code == 403


def test_weak_password_rejected(app):
    assert TestClient(app).post("/auth/register", json={"username": "asha", "password": "short",
                                                        "date_of_birth": "01/01/2000"}).status_code == 422


def test_unauthenticated_access_denied(app):
    c = TestClient(app)
    for method, path in [("get", "/auth/me"), ("get", "/profile/pii"), ("get", "/resume-profiles"),
                         ("get", "/tracks"), ("post", "/resume-profiles"), ("put", "/profile/pii")]:
        assert getattr(c, method)(path).status_code == 401, path


def test_login_logout_flow(client, app):
    assert client.get("/auth/me").json()["username"] == "asha"
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401
    other = TestClient(app)
    assert other.post("/auth/login", json=CREDS).status_code == 200
    assert other.get("/auth/me").status_code == 200


def test_logout_revokes_server_side(client, app):
    token = client.cookies.get("session")
    client.post("/auth/logout")
    replay = TestClient(app, cookies={"session": token})
    assert replay.get("/auth/me").status_code == 401


def test_login_errors_do_not_reveal_which_part_was_wrong(client, app):
    c = TestClient(app)
    bad_pw = c.post("/auth/login", json={"username": "asha", "password": "wrong-password-x"})
    bad_user = c.post("/auth/login", json={"username": "nobody", "password": "wrong-password-x"})
    assert bad_pw.status_code == bad_user.status_code == 401 and bad_pw.json() == bad_user.json()


def test_login_lockout_even_with_correct_password(tmp_path):
    app = create_app(make_settings(tmp_path, login_max_attempts=3))
    TestClient(app).post("/auth/register", json=CREDS)
    c = TestClient(app)
    for _ in range(3):
        assert c.post("/auth/login", json={**CREDS, "password": "wrong-password-x"}).status_code == 401
    r = c.post("/auth/login", json=CREDS)
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_expired_session_rejected(client, settings):
    import sqlite3
    conn = sqlite3.connect(settings.db_path)
    conn.execute("update sessions set expires_at = '2000-01-01T00:00:00+00:00'")
    conn.commit()
    assert client.get("/auth/me").status_code == 401


def test_foreign_origin_blocked_on_state_change(app):
    c = TestClient(app)
    r = c.post("/auth/login", json=CREDS, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    ok = c.post("/auth/login", json={**CREDS, "password": "x"}, headers={"Origin": "http://localhost:5173"})
    assert ok.status_code == 401  # allowed origin reaches the handler


def test_cors_not_granted_to_foreign_origin(app):
    r = TestClient(app).get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_extra_fields_rejected(app):
    r = TestClient(app).post("/auth/register", json={**CREDS, "is_admin": True})
    assert r.status_code == 422


def test_registration_rejects_underage_users_and_stores_valid_dob(app, settings):
    c = TestClient(app)
    young_dob = f"01/01/{date.today().year - 1}"
    underage = c.post("/auth/register", json={**CREDS, "date_of_birth": young_dob})
    assert underage.status_code == 403
    assert underage.json()["detail"] == "You must be at least 18 years old to register"

    assert c.post("/auth/register", json=CREDS).status_code == 201
    import sqlite3
    with sqlite3.connect(settings.db_path) as conn:
        assert conn.execute("select date_of_birth from users").fetchone()[0] == "2000-01-01"


def test_registration_requires_strict_valid_dob_format(app):
    for dob in ("1/1/2000", "31/02/2000", "01-01-2000", "01/01/2999"):
        response = TestClient(app).post("/auth/register", json={**CREDS, "date_of_birth": dob})
        assert response.status_code == 422, dob


def test_age_calculation_changes_on_birthday():
    today = date(2026, 6, 1)
    assert db.age_from_date_of_birth("2008-06-01", today) == 18
    assert db.age_from_date_of_birth("2008-06-02", today) == 17


def test_underage_user_cannot_login(tmp_path):
    app = create_app(make_settings(tmp_path))
    conn = db.connect(make_settings(tmp_path).db_path)
    db.create_user(conn, "asha", hash_password(CREDS["password"]), f"01/01/{date.today().year - 1}")
    conn.close()
    response = TestClient(app).post("/auth/login", json=CREDS)
    assert response.status_code == 403
    assert "session" not in response.headers.get("set-cookie", "")


def test_legacy_user_must_provide_dob_to_login(tmp_path):
    app = create_app(make_settings(tmp_path))
    settings = app.state.settings
    conn = db.connect(settings.db_path)
    db.create_user(conn, "asha", hash_password(CREDS["password"]))
    conn.close()
    client = TestClient(app)
    assert client.post("/auth/login", json={"username": "asha", "password": CREDS["password"]}).status_code == 403
    assert client.post("/auth/login", json=CREDS).status_code == 200
    conn = db.connect(settings.db_path)
    assert conn.execute("select date_of_birth from users").fetchone()[0] == "2000-01-01"
    conn.close()
