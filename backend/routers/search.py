"""Search profiles (what to look for), the site catalog, and search runs."""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .. import database as db
from ..deps import get_current_user, get_db
from ..resume_schemas import TRACKS
from ..schemas import MatchBatchOut, SITE_CATALOG, SearchProfileIn, SearchProfileOut, SearchRunOut, SiteOut
from ..services.job_matcher import MATCH_BATCH_SIZE, MATCH_THRESHOLD
from ..services.search_runner import decode_search_profile, match_pending_batch, run_search

router = APIRouter(prefix="/search", tags=["search"])


def _profile_out(row) -> SearchProfileOut:
    d = decode_search_profile(row)
    return SearchProfileOut(**{k: d[k] for k in SearchProfileOut.model_fields})


def _encode(body: SearchProfileIn) -> dict:
    if body.track_tag not in TRACKS:
        raise HTTPException(422, f"Unknown track '{body.track_tag}'. Known: {', '.join(TRACKS)}")
    d = body.model_dump()
    for k in ("search_terms", "work_modes", "sites"):
        d[k] = json.dumps(d[k])
    return d


def _own(conn, user_id: int, profile_id: int):
    row = db.get_search_profile(conn, user_id, profile_id)
    if not row:
        raise HTTPException(404, "Not found")
    return row


def _run_out(row) -> SearchRunOut:
    return SearchRunOut(id=row["id"], search_profile_id=row["search_profile_id"], track_tag=row["track_tag"],
                        status=row["status"], stored_count=row["stored_count"], started_at=row["started_at"],
                        finished_at=row["finished_at"], params=json.loads(row["params"]),
                        site_results=json.loads(row["site_results"]), audit=json.loads(row["audit"]))


@router.get("/sites", response_model=list[SiteOut])
def sites(_user=Depends(get_current_user)):
    return SITE_CATALOG


@router.post("/profiles", response_model=SearchProfileOut, status_code=201)
def create_profile(body: SearchProfileIn, user=Depends(get_current_user), conn=Depends(get_db)):
    pid = db.create_search_profile(conn, user["id"], _encode(body))
    return _profile_out(db.get_search_profile(conn, user["id"], pid))


@router.get("/profiles", response_model=list[SearchProfileOut])
def list_profiles(track_tag: str | None = None, user=Depends(get_current_user), conn=Depends(get_db)):
    return [_profile_out(r) for r in db.list_search_profiles(conn, user["id"], track_tag)]


@router.get("/profiles/{profile_id}", response_model=SearchProfileOut)
def read_profile(profile_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    return _profile_out(_own(conn, user["id"], profile_id))


@router.put("/profiles/{profile_id}", response_model=SearchProfileOut)
def replace_profile(profile_id: int, body: SearchProfileIn, user=Depends(get_current_user), conn=Depends(get_db)):
    row = _own(conn, user["id"], profile_id)
    if body.track_tag != row["track_tag"]:
        raise HTTPException(422, "track_tag cannot be changed (create a new search profile instead)")
    db.replace_search_profile(conn, user["id"], profile_id, _encode(body))
    return _profile_out(db.get_search_profile(conn, user["id"], profile_id))


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    if not db.delete_search_profile(conn, user["id"], profile_id):
        raise HTTPException(404, "Not found")


@router.post("/profiles/{profile_id}/runs", response_model=SearchRunOut, status_code=202)
def start_run(profile_id: int, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    row = _own(conn, user["id"], profile_id)
    settings, state = request.app.state.settings, request.app.state
    profile = decode_search_profile(row)
    snapshot = {k: profile[k] for k in ("track_tag", "search_terms", "job_type", "location", "country", "work_modes",
                                        "min_stipend_monthly", "currency", "sites", "posted_within_days")}
    verdict, value = db.start_run(conn, user["id"], profile_id, row["track_tag"], json.dumps(snapshot),
                                  settings.scrape_cooldown_seconds)
    if verdict == "running":
        raise HTTPException(409, "A search run is already in progress")
    if verdict == "cooldown":
        raise HTTPException(429, "Please wait before starting another search", headers={"Retry-After": str(value)})
    args = (settings.db_path, settings, value, user["id"], profile, state.scraper, state.sleep, state.llm)
    if state.background_runs:
        threading.Thread(target=run_search, args=args, daemon=True).start()
    else:
        run_search(*args)
    return _run_out(db.get_run(conn, user["id"], value))


@router.post("/runs/{run_id}/match-next", response_model=MatchBatchOut)
def confirm_next_match_batch(run_id: int, request: Request, user=Depends(get_current_user),
                             conn=Depends(get_db)):
    """Explicitly confirm matching the next bounded batch from a completed search run."""
    run = db.get_run(conn, user["id"], run_id)
    if not run:
        raise HTTPException(404, "Not found")
    if run["status"] not in ("completed", "partial"):
        raise HTTPException(409, "Wait for the search run to finish before matching more jobs")
    if request.app.state.llm is None:
        raise HTTPException(503, "Resume matching is unavailable because the language model is not configured")
    pending = db.list_pending_match_jobs(conn, user["id"], run_id)
    if not pending:
        raise HTTPException(409, "There are no pending jobs in this search run")
    if not db.list_latest_active_resume_versions(conn, user["id"]):
        raise HTTPException(409, "Activate at least one confirmed resume before matching jobs")

    batch = match_pending_batch(conn, user["id"], run_id, request.app.state.llm)
    remaining = len(db.list_pending_match_jobs(conn, user["id"], run_id))
    audit = json.loads(run["audit"])
    matching = audit.setdefault("matching", {"attempted": 0, "matched": 0, "below_threshold": 0, "failed": 0})
    for key in ("attempted", "matched", "below_threshold", "failed"):
        matching[key] = int(matching.get(key, 0)) + batch[key]
    matching.update(batch_size=MATCH_BATCH_SIZE, threshold=MATCH_THRESHOLD, remaining=remaining, awaiting_confirmation=remaining > 0)
    db.update_run_audit(conn, user["id"], run_id, json.dumps(audit))
    return MatchBatchOut(search_run_id=run_id, attempted=batch["attempted"], matched=batch["matched"],
                         below_threshold=batch["below_threshold"], failed=batch["failed"], remaining=remaining, awaiting_confirmation=remaining > 0)


@router.get("/runs", response_model=list[SearchRunOut])
def list_runs(user=Depends(get_current_user), conn=Depends(get_db)):
    return [_run_out(r) for r in db.list_runs(conn, user["id"])]


@router.get("/runs/{run_id}", response_model=SearchRunOut)
def read_run(run_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    row = db.get_run(conn, user["id"], run_id)
    if not row:
        raise HTTPException(404, "Not found")
    return _run_out(row)
