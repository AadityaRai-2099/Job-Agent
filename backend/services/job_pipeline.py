"""Scraped rows -> pandas DataFrame -> cleaned, classified, scored, filtered, de-duplicated, capped rows.

Everything here is pure (no network, no DB), so it is fully unit-testable. Scraped text is untrusted data:
it is sanitized, length-capped, and never interpreted.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Mapping

import pandas as pd

from .redaction import strip_contacts
from .trust import TrustResult, assess, is_suspicious

RAW_COLUMNS = ("site", "job_url", "title", "company", "location", "date_posted", "job_type", "interval", "min_amount",
               "max_amount", "currency", "is_remote", "description", "company_url", "company_url_direct", "company_rating",
               "company_reviews_count", "company_industry", "company_num_employees", "company_description", "skills",
               "work_from_home_type")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_MONTHLY_FACTOR = {"yearly": 1 / 12, "monthly": 1.0, "weekly": 52 / 12, "daily": 22.0, "hourly": 160.0}
_HYBRID = re.compile(r"\bhybrid\b", re.I)
_REMOTE = re.compile(r"\b(?:remote|work\s+from\s+home|wfh)\b", re.I)
_ONSITE = re.compile(r"\bon[- ]?site\b|\bwork\s+from\s+office\b|\bin[- ]office\b|\bwfo\b", re.I)
_NEG_REMOTE = re.compile(r"\b(?:no|not|non)[- ]?$", re.I)
DESCRIPTION_LIMIT = 20_000


# ---- scalar cleaning ----------------------------------------------------------------------------------------
def _none(v: Any) -> Any:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return v


def clean_str(v: Any, limit: int) -> str | None:
    v = _none(v)
    if v is None:
        return None
    s = re.sub(r"\s+", " ", _CONTROL.sub(" ", str(v))).strip()
    return s[:limit] or None


def clean_description(v: Any) -> str | None:
    v = _none(v)
    if v is None:
        return None
    s = html.unescape(str(v))
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = strip_contacts(_CONTROL.sub(" ", s))
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    s = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return s[:DESCRIPTION_LIMIT] or None


def _num(v: Any) -> float | None:
    v = _none(v)
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if 0 < f < 1e9 else None


def to_monthly(amount: float | None, interval: Any) -> float | None:
    if amount is None:
        return None
    factor = _MONTHLY_FACTOR.get(str(_none(interval) or "").lower())
    return round(amount * factor, 2) if factor else None


def classify_work_mode(is_remote: Any, wfh_type: Any, title: Any, location: Any, description: Any) -> str:
    """Best-effort: JobSpy has no hybrid filter, so this combines the site's own label, the remote flag and keywords."""
    wt = str(_none(wfh_type) or "").lower()
    if "hybrid" in wt:
        return "hybrid"
    if "remote" in wt or "work from home" in wt:
        return "remote"
    if _none(is_remote) is True:
        return "remote"
    text = f"{_none(title) or ''}\n{_none(location) or ''}\n{str(_none(description) or '')[:3000]}"
    if _HYBRID.search(text):
        return "hybrid"
    for m in _REMOTE.finditer(text):
        if not _NEG_REMOTE.search(text[max(0, m.start() - 6): m.start()]):
            return "remote"
    if _ONSITE.search(text) or "office" in wt or "site" in wt:
        return "onsite"
    return "unknown"


def _norm_words(s: str | None) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (s or "").lower()))


def job_hash(title: str, company: str | None, location: str | None) -> str:
    city = (location or "").split(",")[0]
    return hashlib.sha256(f"{_norm_words(title)}|{_norm_words(company)}|{_norm_words(city)}".encode()).hexdigest()


def _job_type_tokens(v: Any) -> list[str]:
    v = _none(v)
    if v is None:
        return []
    items = v if isinstance(v, (list, tuple)) else str(v).split(",")
    return [t for t in (re.sub(r"[^a-z]", "", str(i).lower()) for i in items) if t]


def _skills(v: Any) -> list[str]:
    v = _none(v)
    if v is None:
        return []
    items = v if isinstance(v, (list, tuple)) else str(v).split(",")
    out = [clean_str(i, 60) for i in items]
    return [i for i in out if i][:40]


def _date(v: Any) -> str | None:
    s = clean_str(v, 40)
    return s[:10] if s and re.match(r"^\d{4}-\d{2}-\d{2}", s) else None


# ---- per-row processing ---------------------------------------------------------------------------------------
def process_row(rec: Mapping[str, Any], profile: Mapping[str, Any], min_trust: int) -> tuple[dict | None, str | None, TrustResult | None]:
    """Returns (clean_row, rejection_reason, trust). Trust is computed on the RAW record, before contacts are stripped."""
    url, title = clean_str(rec.get("job_url"), 1000), clean_str(rec.get("title"), 200)
    if not title or not url or not re.match(r"^https?://", url, re.I):
        return None, "invalid_record", None

    trust = assess(rec)
    if is_suspicious(trust, min_trust):
        return None, "suspicious", trust

    wanted = profile["job_type"]
    types = _job_type_tokens(rec.get("job_type"))
    if types and wanted not in types:
        return None, "job_type_mismatch", trust

    company, location = clean_str(rec.get("company"), 150), clean_str(rec.get("location"), 150)
    mode = classify_work_mode(rec.get("is_remote"), rec.get("work_from_home_type"), title, location, rec.get("description"))
    if mode != "unknown" and mode not in profile["work_modes"]:
        return None, "work_mode_mismatch", trust

    smin, smax = _num(rec.get("min_amount")), _num(rec.get("max_amount"))
    interval = clean_str(rec.get("interval"), 10)
    currency = (clean_str(rec.get("currency"), 3) or "").upper() or None
    mmin, mmax = to_monthly(smin, interval), to_monthly(smax, interval)
    floor, top = profile.get("min_stipend_monthly"), (mmax if mmax is not None else mmin)
    if floor and top is not None and currency in (None, profile.get("currency")) and top < floor:
        return None, "below_min_stipend", trust

    rating = _num(rec.get("company_rating"))
    row = {
        "site": clean_str(rec.get("site"), 20) or "unknown", "job_hash": job_hash(title, company, location),
        "title": title, "company": company, "location": location, "job_url": url,
        "description": clean_description(rec.get("description")),
        "job_type": ",".join(types) or None, "work_mode": mode,
        "salary_min": smin, "salary_max": smax, "salary_currency": currency, "salary_interval": interval,
        "salary_monthly_min": mmin, "salary_monthly_max": mmax, "date_posted": _date(rec.get("date_posted")),
        "listed_skills": json.dumps(_skills(rec.get("skills"))),
        "company_url": (u if (u := clean_str(rec.get("company_url") or rec.get("company_url_direct"), 500)) and re.match(r"^https?://", u, re.I) else None),
        "company_rating": rating, "trust_score": trust.score,
        "trust_checks": json.dumps(trust.checks), "risk_flags": json.dumps(trust.flags),
    }
    return row, None, trust


# ---- pool evaluation + selection --------------------------------------------------------------------------------
@dataclass
class EvalResult:
    frame: pd.DataFrame
    counts: Counter = field(default_factory=Counter)
    rejection_reasons: Counter = field(default_factory=Counter)
    check_failures: dict = field(default_factory=lambda: defaultdict(Counter))


def frame_from_rows(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows).reindex(columns=list(RAW_COLUMNS))
    return df.astype(object).where(df.notna(), None)


def evaluate(rows: list[dict], profile: Mapping[str, Any], known_hashes: set[str], min_trust: int) -> EvalResult:
    result = EvalResult(frame=pd.DataFrame())
    kept: list[dict] = []
    for rec in frame_from_rows(rows).to_dict("records"):
        result.counts["fetched"] += 1
        row, reason, trust = process_row(rec, profile, min_trust)
        if trust:
            for name, ok in trust.checks.items():
                if not ok:
                    result.check_failures[clean_str(rec.get("site"), 20) or "unknown"][name] += 1
        if reason:
            result.counts[reason] += 1
            if reason == "suspicious":
                for flag in (trust.hard_reasons if trust.hard_fail else trust.flags):
                    result.rejection_reasons[flag] += 1
            continue
        kept.append(row)
    if not kept:
        return result

    df = pd.DataFrame(kept)
    df["has_salary"] = df["salary_monthly_max"].notna().astype(int)
    df["richness"] = df["has_salary"] + (df["description"].fillna("").str.len() >= 150).astype(int) + df["trust_score"]
    df = df.sort_values("richness", ascending=False, kind="stable")
    deduped = df.drop_duplicates("job_hash", keep="first")  # same job on several sites -> keep the richest copy
    result.counts["duplicate_in_run"] = len(df) - len(deduped)
    known = deduped["job_hash"].isin(known_hashes)
    result.counts["already_known"] = int(known.sum())
    result.frame = deduped[~known].reset_index(drop=True)
    return result


def select_round_robin(df: pd.DataFrame, cap: int) -> pd.DataFrame:
    """Best-ranked first (trust, has salary, newest), taking turns across sites so no single site dominates."""
    if df.empty:
        return df
    ranked = df.assign(_d=df["date_posted"].fillna("")).sort_values(
        ["trust_score", "has_salary", "_d", "richness"], ascending=False, kind="stable")
    queues = {site: list(group.index) for site, group in ranked.groupby("site", sort=True)}
    picked: list[int] = []
    while len(picked) < cap and any(queues.values()):
        for site in sorted(queues):
            if queues[site] and len(picked) < cap:
                picked.append(queues[site].pop(0))
    return ranked.loc[picked].drop(columns=["_d"])
