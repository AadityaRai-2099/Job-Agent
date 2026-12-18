"""Read-only job endpoints. Every row carries its track_tag; filter by track to keep job types apart."""
from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import database as db
from ..deps import get_current_user, get_db
from ..schemas import JobList, JobOut, JobStatsOut, JobSummary

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _fields(row) -> dict:
    return dict(
        id=row["id"], track_tag=row["track_tag"], site=row["site"], title=row["title"], company=row["company"],
        location=row["location"], job_type=row["job_type"], work_mode=row["work_mode"],
        salary_min=row["salary_min"], salary_max=row["salary_max"], salary_currency=row["salary_currency"],
        salary_interval=row["salary_interval"], salary_monthly_min=row["salary_monthly_min"],
        salary_monthly_max=row["salary_monthly_max"], date_posted=row["date_posted"], job_url=row["job_url"],
        trust_score=row["trust_score"], trust_pct=row["trust_score"] * 20, trust_checks=json.loads(row["trust_checks"]),
        risk_flags=json.loads(row["risk_flags"]), listed_skills=json.loads(row["listed_skills"]),
        company_url=row["company_url"], company_rating=row["company_rating"], status=row["status"],
        run_id=row["run_id"], matched_profile_id=row["matched_profile_id"], match_score=row["match_score"],
        match_status=row["match_status"], match_error=row["match_error"])


@router.get("", response_model=JobList)
def list_jobs(track_tag: str | None = None, run_id: int | None = None, site: str | None = None,
              work_mode: Literal["remote", "hybrid", "onsite", "unknown"] | None = None,
              min_trust: int | None = Query(None, ge=0, le=5), has_salary: bool | None = None,
              status: str | None = None, sort: Literal["newest", "trust", "salary", "match"] = "newest",
              limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
              user=Depends(get_current_user), conn=Depends(get_db)):
    total, rows = db.list_jobs(conn, user["id"], track_tag=track_tag, run_id=run_id, site=site, work_mode=work_mode,
                               min_trust=min_trust, has_salary=has_salary, status=status, sort=sort, limit=limit, offset=offset)
    return JobList(total=total, items=[JobSummary(**_fields(r)) for r in rows])


@router.get("/stats", response_model=list[JobStatsOut])
def stats(user=Depends(get_current_user), conn=Depends(get_db)):
    return [dict(r) for r in db.job_stats(conn, user["id"])]


@router.get("/{job_id}", response_model=JobOut)
def read_job(job_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    row = db.get_job(conn, user["id"], job_id)
    if not row:
        raise HTTPException(404, "Not found")
    evidence = json.loads(row["match_evidence_json"]) if row["match_evidence_json"] else None
    return JobOut(**_fields(row), description=row["description"], match_evidence=evidence)
