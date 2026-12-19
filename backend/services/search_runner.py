"""One search run: scrape (site by site, politely) -> evaluate -> replace discarded jobs -> cap -> store -> audit.

The pool is deliberately larger than the cap so suspicious/filtered jobs can be replaced by the next candidates.
If the pool is still short after discards, further result pages are fetched (bounded rounds).
"""
from __future__ import annotations

import json
import logging
import math
import random
import time
from typing import Any, Callable

from .. import database as db
from ..config import Settings
from .gemini import LLMClient
from .job_pipeline import evaluate, select_round_robin
from .job_matcher import MATCH_BATCH_SIZE, MATCH_THRESHOLD, MatchError, match_job, qualifies, shortlist_jobs
from .job_scraper import ScrapeError, Scraper

log = logging.getLogger(__name__)
COUNT_KEYS = ("fetched", "invalid_record", "suspicious", "job_type_mismatch", "work_mode_mismatch", "below_min_stipend",
              "duplicate_in_run", "already_known")


def decode_search_profile(row) -> dict:
    d = dict(row)
    for k in ("search_terms", "work_modes", "sites"):
        d[k] = json.loads(d[k])
    return d


def _pause(settings: Settings, sleep: Callable[[float], None]) -> None:
    if settings.scrape_site_delay_seconds:
        sleep(random.uniform(settings.scrape_site_delay_seconds, 2 * settings.scrape_site_delay_seconds))


def run_search(db_path, settings: Settings, run_id: int, user_id: int, profile: dict, scrape: Scraper,
               sleep: Callable[[float], None] = time.sleep, llm: LLMClient | None = None) -> None:
    conn = db.connect(db_path)
    try:
        _run(conn, settings, run_id, user_id, profile, scrape, sleep, llm)
    except Exception as exc:  # noqa: BLE001  never leave a run stuck in 'running'
        log.error("search run %s failed: %s", run_id, type(exc).__name__)
        db.finish_run(conn, run_id, "failed", "{}", json.dumps({"error": "internal_error"}), 0)
    finally:
        conn.close()


def match_pending_batch(conn, user_id: int, run_id: int, llm: LLMClient | None) -> dict:
    pending = [dict(row) for row in db.list_pending_match_jobs(conn, user_id, run_id)]
    if not pending or llm is None:
        return {"attempted": 0, "matched": 0, "below_threshold": 0, "failed": 0, "remaining": len(pending)}
    resume_rows = db.list_latest_active_resume_versions(conn, user_id)
    if not resume_rows:
        return {"attempted": 0, "matched": 0, "below_threshold": 0, "failed": 0, "remaining": len(pending)}

    selected = shortlist_jobs(pending, resume_rows, MATCH_BATCH_SIZE)
    track = pending[0]["track_tag"]
    primary = next((row for row in resume_rows if row["track_tag"] == track), None)
    stats = {"attempted": len(selected), "matched": 0, "below_threshold": 0, "failed": 0,
             "remaining": len(pending) - len(selected)}
    for job in selected:
        try:
            result = match_job(job, resume_rows, llm)
            passed = qualifies(result.fit_score)
            db.update_job_match(
                conn, user_id, job["id"], profile_id=primary["profile_id"] if primary else None,
                score=result.fit_score, status="matched", error=None,
                evidence_json=result.model_dump_json(exclude_none=False),
                job_status="matched" if passed else None,   # scored below the threshold stays 'discovered'
            )
            stats["matched" if passed else "below_threshold"] += 1
        except MatchError as exc:
            db.update_job_match(conn, user_id, job["id"], profile_id=None, score=None, status="failed",
                                error=exc.code, evidence_json=None)
            stats["failed"] += 1
    return stats


def _run(conn, settings: Settings, run_id: int, user_id: int, profile: dict, scrape: Scraper, sleep,
         llm: LLMClient | None = None) -> None:
    cap, track = settings.max_jobs_per_run, profile["track_tag"]
    sites, terms = profile["sites"], profile["search_terms"]
    pool = math.ceil(cap * settings.scrape_overfetch_pct / 100)
    per_call = max(5, math.ceil(pool / (len(sites) * len(terms))))
    known = db.known_job_hashes(conn, user_id, track)

    state: dict[str, dict[str, Any]] = {f"{s}|{t}": {"site": s, "term": t, "requested": 0, "returned": 0, "offset": 0,
                                                       "error": None, "exhausted": False} for s in sites for t in terms}
    rows: list[dict] = []
    ev = evaluate([], profile, known, settings.min_trust_score)
    rounds, first_call = 0, True
    for rounds in range(1, settings.scrape_max_rounds + 1):
        active = [k for k, v in state.items() if not v["error"] and not v["exhausted"]]
        if not active:
            rounds -= 1
            break
        for key in active:
            st = state[key]
            if not first_call:
                _pause(settings, sleep)
            first_call = False
            params = {"search_term": st["term"], "location": profile["location"], "country": profile["country"],
                      "job_type": profile["job_type"], "is_remote": profile["work_modes"] == ["remote"],
                      "hours_old": profile["posted_within_days"] * 24, "results_wanted": per_call, "offset": st["offset"]}
            try:
                got = scrape(st["site"], params)
            except ScrapeError as exc:
                st["error"] = exc.code
                continue
            except Exception:  # noqa: BLE001
                st["error"] = "scraper_error"
                continue
            st["requested"] += per_call
            st["returned"] += len(got)
            st["offset"] += per_call
            st["exhausted"] = len(got) < per_call
            rows.extend({**r, "site": st["site"]} for r in got if isinstance(r, dict))
        ev = evaluate(rows, profile, known, settings.min_trust_score)
        if len(ev.frame) >= cap:
            break

    chosen = select_round_robin(ev.frame, cap)
    records = chosen.to_dict("records")
    for r in records:
        r.update(track_tag=track, search_profile_id=profile["id"], run_id=run_id, match_status="pending",
                 match_error=None, match_score=None, matched_profile_id=None, match_evidence_json=None)
    stored = db.insert_jobs(conn, user_id, records)
    matching = match_pending_batch(conn, user_id, run_id, llm)

    errors = [v for v in state.values() if v["error"]]
    status = "failed" if len(errors) == len(state) else "partial" if errors else "completed"
    counts = {k: int(ev.counts.get(k, 0)) for k in COUNT_KEYS}
    counts.update(eligible=len(ev.frame), stored=stored, rounds=rounds, cap=cap)
    audit = {"counts": counts, "rejection_reasons": dict(ev.rejection_reasons),
             "check_failures_by_site": {s: dict(c) for s, c in ev.check_failures.items()},
             "min_trust_score": settings.min_trust_score,
             "matching": {**matching, "batch_size": MATCH_BATCH_SIZE, "threshold": MATCH_THRESHOLD,
                          "awaiting_confirmation": matching["remaining"] > 0}}
    site_results = {k: {"requested": v["requested"], "returned": v["returned"], "error": v["error"]} for k, v in state.items()}
    db.finish_run(conn, run_id, status, json.dumps(site_results), json.dumps(audit), stored)
