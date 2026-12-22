"""Ranks matched jobs for the user's review queue (Phase 5). Pure functions; nothing here changes any data.

The 75% match gate decides WHICH jobs reach the queue. This decides the ORDER inside it:
  match 35 + trust 15 + salary 15 + experience 15 + freshness 10 + location 10 = 100 points.
Location, work mode and minimum stipend are already hard filters at discovery; here they only break ties.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

WEIGHTS = {"match": 35, "trust": 15, "salary": 15, "experience": 15, "freshness": 10, "location": 10}

_FRESHER = re.compile(r"\b(freshers?|entry[- ]level|no experience (?:is )?(?:required|needed)|0\s*(?:-|to)\s*1\s*years?)\b", re.I)
_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|to|\u2013)\s*(\d{1,2}))?\s*\+?\s*(?:years?|yrs?)\b", re.I)
_EXPERIENCE_WORD = re.compile(r"experience|exp\b", re.I)


@dataclass
class Factor:
    value: float      # 0..1
    points: float
    note: str


def required_years(text: str | None) -> float | None:
    """Smallest 'N years' figure that sits next to the word experience. 'Freshers welcome' counts as 0. None = not stated."""
    if not text:
        return None
    if _FRESHER.search(text):
        return 0.0
    best: float | None = None
    for m in _YEARS.finditer(text):
        window = text[max(0, m.start() - 50): m.end() + 50]
        if _EXPERIENCE_WORD.search(window):
            low = float(m.group(1))
            best = low if best is None else min(best, low)
    return best


def _salary(job, profile_min: float | None) -> tuple[float, str]:
    top = job["salary_monthly_max"]
    if top is None:
        return 0.5, "salary not listed"
    if not profile_min:
        return 0.8, "salary listed"
    return (1.0, "meets your minimum") if top >= profile_min else (max(0.1, top / profile_min), "below your minimum")


def _experience(req: float | None, max_years: float) -> tuple[float, str]:
    if req is None:
        return 0.6, "experience not stated"
    if req <= max_years:
        return 1.0, f"asks for {req:g}+ years, within your {max_years:g}"
    return (0.4, f"asks for {req:g}+ years, one year over") if req <= max_years + 1 else (0.1, f"asks for {req:g}+ years")


def _freshness(posted: str | None, today: date) -> tuple[float, str]:
    try:
        days = (today - datetime.fromisoformat(str(posted)[:10]).date()).days
    except (TypeError, ValueError):
        return 0.4, "posting date unknown"
    for limit, value in ((3, 1.0), (7, 0.8), (14, 0.5), (30, 0.2)):
        if days <= limit:
            return value, f"posted {max(days, 0)} days ago"
    return 0.05, f"posted {days} days ago"


def _location(job, wanted: str | None) -> tuple[float, str]:
    if job["work_mode"] == "remote":
        return 1.0, "remote"
    if not wanted:
        return 0.6, "no preferred location on file"
    city = wanted.split(",")[0].strip().lower()
    return (1.0, "in your preferred city") if city and city in (job["location"] or "").lower() else (0.3, "outside your preferred city")


def rank_job(job, search_profile, max_experience_years: float = 1.0, today: date | None = None) -> tuple[int, dict[str, Factor], float | None]:
    today = today or date.today()
    req = required_years(f"{job['title'] or ''}\n{job['description'] or ''}")
    parts = {
        "match": ((job["match_score"] or 0) / 100, f"scored {job['match_score'] or 0:g}%"),
        "trust": ((job["trust_score"] or 0) / 5, f"trust {job['trust_score']}/5"),
        "salary": _salary(job, search_profile["min_stipend_monthly"] if search_profile else None),
        "experience": _experience(req, max_experience_years),
        "freshness": _freshness(job["date_posted"], today),
        "location": _location(job, search_profile["location"] if search_profile else None),
    }
    factors = {k: Factor(round(v, 2), round(WEIGHTS[k] * v, 1), note) for k, (v, note) in parts.items()}
    return round(sum(f.points for f in factors.values())), factors, req
