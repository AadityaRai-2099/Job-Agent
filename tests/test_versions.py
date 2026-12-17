import sqlite3

import pytest

from backend import database as db
from samples import AI_ML

EDITED = {**AI_ML, "summary": "Edited summary for version two."}


def new_profile(c):
    return c.post("/resume-profiles", json={"track_tag": "ai_ml", "label": "ML", "parsed_json": AI_ML}).json()["id"]


def edit(c, pid, payload=EDITED):
    r = c.post(f"/resume-profiles/{pid}/versions", json={"parsed_json": payload})
    assert r.status_code == 201
    return r.json()["version_no"]


def activate(c, pid, n):
    return c.post(f"/resume-profiles/{pid}/versions/{n}/activate")


def statuses(c, pid):
    return [(v["version_no"], v["status"]) for v in c.get(f"/resume-profiles/{pid}/versions").json()]


def test_new_version_is_draft_and_does_not_replace_active(client_pii):
    pid = new_profile(client_pii)
    activate(client_pii, pid, 1)
    assert edit(client_pii, pid) == 2
    prof = client_pii.get(f"/resume-profiles/{pid}").json()
    assert prof["active_version_no"] == 1 and prof["parsed_json"]["summary"] == AI_ML["summary"]  # v2 draft is NOT used
    assert statuses(client_pii, pid) == [(1, "confirmed"), (2, "draft")]


def test_activating_latest_keeps_old_version_but_only_latest_is_active(client_pii, settings):
    pid = new_profile(client_pii)
    activate(client_pii, pid, 1)
    edit(client_pii, pid)
    activate(client_pii, pid, 2)
    assert statuses(client_pii, pid) == [(1, "superseded"), (2, "confirmed")]
    conn = db.connect(settings.db_path)
    active = db.get_active_version(conn, 1, pid)
    assert active["version_no"] == 2 and "Edited summary" in active["anonymized_profile_json"]
    assert conn.execute("select count(*) from resume_profile_versions where profile_id=?", (pid,)).fetchone()[0] == 2  # nothing deleted
    assert client_pii.get(f"/resume-profiles/{pid}").json()["parsed_json"]["summary"] == EDITED["summary"]


def test_unconfirmed_drafts_are_superseded_not_deleted(client_pii):
    pid = new_profile(client_pii)
    edit(client_pii, pid)
    edit(client_pii, pid)
    assert statuses(client_pii, pid) == [(1, "superseded"), (2, "superseded"), (3, "draft")]
    assert client_pii.get(f"/resume-profiles/{pid}").json()["active_version_no"] is None


def test_explicit_restore_of_an_older_version(client_pii):
    pid = new_profile(client_pii)
    activate(client_pii, pid, 1)
    edit(client_pii, pid)
    activate(client_pii, pid, 2)
    assert activate(client_pii, pid, 1).json()["status"] == "confirmed"
    assert statuses(client_pii, pid) == [(1, "confirmed"), (2, "superseded")]


def test_only_one_confirmed_per_profile_enforced_by_db(client_pii, settings):
    pid = new_profile(client_pii)
    activate(client_pii, pid, 1)
    edit(client_pii, pid)
    conn = sqlite3.connect(settings.db_path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("update resume_profile_versions set status='confirmed' where profile_id=? and version_no=2", (pid,))


def test_versions_are_immutable_through_the_api(client_pii):
    pid = new_profile(client_pii)
    assert client_pii.patch(f"/resume-profiles/{pid}/versions/1", json={"parsed_json": EDITED}).status_code == 405
    assert client_pii.delete(f"/resume-profiles/{pid}/versions/1").status_code == 405
    assert client_pii.get(f"/resume-profiles/{pid}/versions/1").json()["parsed_json"]["summary"] == AI_ML["summary"]


def test_history_endpoint_reads_old_versions_only_when_asked(client_pii):
    pid = new_profile(client_pii)
    activate(client_pii, pid, 1)
    edit(client_pii, pid)
    activate(client_pii, pid, 2)
    assert client_pii.get(f"/resume-profiles/{pid}/versions/1").json()["parsed_json"]["summary"] == AI_ML["summary"]
    assert client_pii.get(f"/resume-profiles/{pid}/versions/9").status_code == 404
    assert activate(client_pii, pid, 9).status_code == 404
