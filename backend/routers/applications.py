"""Phase 5 (plan A: prepare only). The agent ranks matched jobs, shows the evidence and advice-only resume tips, and hands
the user their ORIGINAL uploaded resume plus the posting link. It never submits anything and never edits a resume.

Every status change below is the user's own decision, made by an explicit request:
matched -> approved ("I will apply") -> submitted ("I applied") ; matched/approved -> rejected ; approved/rejected -> matched.
"""
from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response as RawResponse

from .. import database as db
from ..deps import get_current_user, get_db
from ..schemas import (ApplicationOut, ApplyLinks, DecisionOut, JobOut, QueueItem, RankFactor, ResumeInfo, ResumeTip)
from ..services.job_ranker import rank_job
from ..services.resume_tips import resume_tips
from .jobs import _fields

router = APIRouter(prefix="/applications", tags=["applications"])
_DOWNLOADABLE = ("approved", "submitted")


def _http_only(url: str | None) -> str | None:
    return url if url and url.lower().startswith(("http://", "https://")) else None


def _job(conn, user_id: int, job_id: int):
    row = db.get_job(conn, user_id, job_id)
    if not row:
        raise HTTPException(404, "Not found")
    return row


def _search_profile(conn, user_id: int, row):
    if not row["search_profile_id"]:
        return None
    return conn.execute("SELECT * FROM search_profiles WHERE id = ? AND user_id = ?", (row["search_profile_id"], user_id)).fetchone()


def _factors(raw) -> dict[str, RankFactor]:
    return {k: RankFactor(value=f.value, points=f.points, note=f.note) for k, f in raw.items()}


def _resume_info(conn, user_id: int, row) -> tuple[ResumeInfo, object | None]:
    if not row["matched_profile_id"]:
        return ResumeInfo(), None
    version = db.get_active_version(conn, user_id, row["matched_profile_id"])
    profile = db.get_profile(conn, user_id, row["matched_profile_id"])
    if not version or not profile:
        return ResumeInfo(), None
    has = db.has_original(conn, version["id"])
    return ResumeInfo(profile_id=profile["id"], label=profile["label"], track_tag=profile["track_tag"],
                      version_no=version["version_no"], original_available=has,
                      download_available=has and row["status"] in _DOWNLOADABLE), version


@router.get("/queue", response_model=list[QueueItem])
def queue(track_tag: str | None = None, status: Literal["matched", "approved", "submitted", "rejected"] = "matched",
          max_experience_years: float = Query(1, ge=0, le=15), limit: int = Query(50, ge=1, le=100),
          user=Depends(get_current_user), conn=Depends(get_db)):
    """Jobs that cleared the match threshold, best first. `max_experience_years` is how much experience you have (default 1)."""
    _, rows = db.list_jobs(conn, user["id"], track_tag=track_tag, status=status, sort="match", limit=100, offset=0)
    profiles: dict[int | None, object] = {}
    ranked = []
    for row in rows:
        sp_id = row["search_profile_id"]
        if sp_id not in profiles:
            profiles[sp_id] = _search_profile(conn, user["id"], row)
        score, factors, _ = rank_job(row, profiles[sp_id], max_experience_years)
        ranked.append((score, row["match_score"] or 0, row["id"], row, factors))
    ranked.sort(key=lambda t: (-t[0], -t[1], -t[2]))
    return [QueueItem(job_id=r["id"], title=r["title"], company=r["company"], location=r["location"], work_mode=r["work_mode"],
                      site=r["site"], track_tag=r["track_tag"], status=r["status"], match_score=r["match_score"],
                      trust_score=r["trust_score"], date_posted=r["date_posted"], rank_score=score,
                      rank_factors=_factors(f), apply_url=_http_only(r["job_url"]))
            for score, _, _, r, f in ranked[:limit]]


@router.get("/{job_id}", response_model=ApplicationOut)
def review(job_id: int, max_experience_years: float = Query(1, ge=0, le=15),
           user=Depends(get_current_user), conn=Depends(get_db)):
    row = _job(conn, user["id"], job_id)
    score, factors, req = rank_job(row, _search_profile(conn, user["id"], row), max_experience_years)
    info, version = _resume_info(conn, user["id"], row)
    tips = resume_tips(json.loads(version["anonymized_profile_json"]), row["title"], row["description"],
                       json.loads(row["listed_skills"] or "[]")) if version else []
    evidence = json.loads(row["match_evidence_json"]) if row["match_evidence_json"] else None
    actions = {"matched": ["approve", "reject"], "approved": ["download_resume", "mark_applied", "reopen"],
               "submitted": ["download_resume"], "rejected": ["reopen"]}.get(row["status"], [])
    return ApplicationOut(
        job=JobOut(**_fields(row), description=row["description"], match_evidence=evidence),
        rank_score=score, rank_factors=_factors(factors), required_years=req,
        apply=ApplyLinks(posting_url=_http_only(row["job_url"]), company_url=_http_only(row["company_url"]), site=row["site"]),
        resume=info, tips=[ResumeTip(**t) for t in tips], next_actions=actions)


@router.get("/{job_id}/resume")
def download_resume(job_id: int, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    """The exact file you uploaded (byte for byte), for the resume this job was matched with. Available after you approve."""
    row = _job(conn, user["id"], job_id)
    if row["status"] not in _DOWNLOADABLE:
        raise HTTPException(409, "Approve this job first; your resume is handed back once you have decided to apply")
    info, version = _resume_info(conn, user["id"], row)
    if not version or not info.original_available:
        raise HTTPException(404, "No uploaded file is on record for this resume. Upload the PDF again (the same file is fine)")
    stored = db.get_original(conn, user["id"], version["id"])
    data = request.app.state.cipher.decrypt_bytes(bytes(stored["pdf_enc"]))
    return RawResponse(data, media_type="application/pdf",
                       headers={"Content-Disposition": f'attachment; filename="resume_{info.track_tag}_v{info.version_no}.pdf"',
                                "Cache-Control": "no-store", "X-Content-SHA256": stored["sha256"]})


def _decide(job_id: int, new: str, allowed: tuple[str, ...], user, conn, why: str) -> DecisionOut:
    _job(conn, user["id"], job_id)
    if not db.set_job_status(conn, user["id"], job_id, new, allowed):
        raise HTTPException(409, why)
    return DecisionOut(job_id=job_id, status=new)


@router.post("/{job_id}/approve", response_model=DecisionOut)
def approve(job_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    return _decide(job_id, "approved", ("matched",), user, conn, "Only a job waiting in your queue can be approved")


@router.post("/{job_id}/reject", response_model=DecisionOut)
def reject(job_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    return _decide(job_id, "rejected", ("matched", "approved"), user, conn, "Only a queued or approved job can be rejected")


@router.post("/{job_id}/applied", response_model=DecisionOut)
def mark_applied(job_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    """You tell us you applied yourself. This only records your word; nothing is sent anywhere."""
    return _decide(job_id, "submitted", ("approved",), user, conn, "Approve the job before marking it as applied")


@router.post("/{job_id}/reopen", response_model=DecisionOut)
def reopen(job_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    return _decide(job_id, "matched", ("approved", "rejected"), user, conn, "Only an approved or rejected job can be reopened")
