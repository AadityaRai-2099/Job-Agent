"""API request/response models (separate from the per-track resume schemas)."""
from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, StringConstraints, field_validator

from .database import normalize_date_of_birth

MIN_PASSWORD_LENGTH = 12


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(ApiModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")]
    password: Annotated[str, StringConstraints(min_length=MIN_PASSWORD_LENGTH, max_length=128)]
    date_of_birth: str

    @field_validator("date_of_birth")
    @classmethod
    def _date_of_birth(cls, value: str) -> str:
        normalize_date_of_birth(value)
        return value


class LoginRequest(ApiModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    date_of_birth: str | None = None

    @field_validator("date_of_birth")
    @classmethod
    def _date_of_birth(cls, value: str | None) -> str | None:
        if value is not None:
            normalize_date_of_birth(value)
        return value


class UserOut(ApiModel):
    id: int
    username: str


_PHONE = re.compile(r"^\+?[\d\s().-]{7,20}$")


def _host_ok(url: HttpUrl, domain: str) -> HttpUrl:
    host = (url.host or "").lower()
    if host != domain and not host.endswith("." + domain):
        raise ValueError(f"URL must be on {domain}")
    return url


class PIIIn(ApiModel):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    email: EmailStr
    phone: str
    linkedin_url: HttpUrl
    github_url: HttpUrl | None = None
    portfolio_url: HttpUrl | None = None
    other_links: Annotated[list[HttpUrl], Field(max_length=5)] = []

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        v = v.strip()
        if not _PHONE.match(v) or len(re.sub(r"\D", "", v)) < 7:
            raise ValueError("Invalid phone number")
        return v

    @field_validator("linkedin_url")
    @classmethod
    def _li(cls, v: HttpUrl) -> HttpUrl:
        return _host_ok(v, "linkedin.com")

    @field_validator("github_url")
    @classmethod
    def _gh(cls, v: HttpUrl | None) -> HttpUrl | None:
        return v if v is None else _host_ok(v, "github.com")


class PIIOut(ApiModel):
    full_name: str
    email: str
    phone: str
    linkedin_url: str
    github_url: str | None = None
    portfolio_url: str | None = None
    other_links: list[str] = []


TrackTag = Annotated[str, StringConstraints(pattern=r"^[a-z_]{2,30}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Role = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class ResumeProfileCreate(ApiModel):
    """Manual JSON path (dev/testing). Creates the profile with version 1 as a DRAFT."""
    track_tag: TrackTag
    label: Label
    target_roles: Annotated[list[Role], Field(max_length=10)] = []
    parsed_json: dict[str, Any]
    is_active: bool = True


class ResumeProfileMetaUpdate(ApiModel):  # track_tag is immutable; content changes go through versions
    label: Label | None = None
    target_roles: Annotated[list[Role], Field(max_length=10)] | None = None
    is_active: bool | None = None


class VersionCreate(ApiModel):
    parsed_json: dict[str, Any]


class UploadMeta(ApiModel):
    track_tag: TrackTag
    label: Label | None = None
    target_roles: Annotated[list[Role], Field(max_length=10)] = []
    profile_id: int | None = None


class ResumeProfileOut(ApiModel):
    id: int
    track_tag: str
    label: str
    target_roles: list[str]
    is_active: bool
    active_version_no: int | None          # the confirmed version, if any
    parsed_json: dict[str, Any] | None     # content of the ACTIVE version only
    latest_version_no: int | None
    latest_status: str | None
    created_at: str
    updated_at: str


class VersionSummary(ApiModel):
    profile_id: int
    version_no: int
    status: str
    schema_version: str
    parser_meta: dict[str, Any]
    created_at: str
    confirmed_at: str | None = None
    duplicate: bool = False


class VersionOut(VersionSummary):
    parsed_json: dict[str, Any]


# ---- Phase 3: search profiles, runs, jobs -----------------------------------------------------------------------
from typing import Literal  # noqa: E402

SITE_CATALOG = [
    {"id": "linkedin", "label": "LinkedIn", "enabled": True},
    {"id": "naukri", "label": "Naukri", "enabled": True},
    {"id": "indeed", "label": "Indeed", "enabled": True},
    {"id": "glassdoor", "label": "Glassdoor", "enabled": False},
    {"id": "ziprecruiter", "label": "ZipRecruiter", "enabled": False},
    {"id": "google", "label": "Google Jobs", "enabled": False},
]
SiteId = Literal["linkedin", "naukri", "indeed"]  # must equal the enabled catalog entries (tested)
SiteCatalogId = Literal["linkedin", "naukri", "indeed", "glassdoor", "ziprecruiter", "google"]
CountryId = Literal["india", "usa", "uk", "canada", "australia", "singapore", "germany"]
SearchTerm = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60, pattern=r"^[\w +#./&'-]+$")]
LocationText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80, pattern=r"^[\w ,.'()/-]+$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class SearchProfileIn(ApiModel):
    """The form shown after sign-in. One search profile per track/search; jobs it finds inherit its track_tag."""
    track_tag: TrackTag
    label: Label
    search_terms: Annotated[list[SearchTerm], Field(min_length=1, max_length=3)]
    job_type: Literal["internship", "fulltime", "parttime", "contract"]
    location: LocationText
    country: CountryId = "india"
    work_modes: Annotated[list[Literal["remote", "hybrid", "onsite"]], Field(min_length=1, max_length=3)] = ["remote", "hybrid", "onsite"]
    min_stipend_monthly: Annotated[int, Field(ge=0, le=10_000_000)] | None = None
    currency: Currency = "INR"
    sites: Annotated[list[SiteId], Field(min_length=1, max_length=3)]
    posted_within_days: Annotated[int, Field(ge=1, le=30)] = 14

    @field_validator("search_terms", "work_modes", "sites")
    @classmethod
    def _unique(cls, v: list) -> list:
        return list(dict.fromkeys(v))


class SearchProfileOut(SearchProfileIn):
    id: int
    created_at: str
    updated_at: str


class SearchRunOut(ApiModel):
    id: int
    search_profile_id: int | None
    track_tag: str
    status: str
    stored_count: int
    started_at: str
    finished_at: str | None
    params: dict[str, Any]
    site_results: dict[str, Any]
    audit: dict[str, Any]


class MatchBatchOut(ApiModel):
    search_run_id: int
    attempted: int
    matched: int            # scored at or above the match threshold -> job status 'matched'
    below_threshold: int    # scored fine but under the threshold -> job stays 'discovered'
    failed: int
    remaining: int
    awaiting_confirmation: bool


class TrackOut(ApiModel):
    slug: str
    label: str
    description: str
    schema_version: str
    json_schema: dict[str, Any]


class SiteOut(ApiModel):
    id: SiteCatalogId
    label: str
    enabled: bool


class JobStatsOut(ApiModel):
    track_tag: str
    total: int
    avg_trust: float
    with_salary: int


class JobSummary(ApiModel):
    id: int
    track_tag: str
    site: str
    title: str
    company: str | None
    location: str | None
    job_type: str | None
    work_mode: str
    salary_min: float | None
    salary_max: float | None
    salary_currency: str | None
    salary_interval: str | None
    salary_monthly_min: float | None
    salary_monthly_max: float | None
    date_posted: str | None
    job_url: str
    trust_score: int            # 0-5: number of security checks passed (higher = safer)
    trust_pct: int              # trust_score * 20
    trust_checks: dict[str, bool]
    risk_flags: list[str]
    listed_skills: list[str]
    company_url: str | None
    company_rating: float | None
    status: str
    run_id: int | None
    matched_profile_id: int | None
    match_score: int | None
    match_status: Literal["pending", "matched", "failed"]
    match_error: str | None


class JobOut(JobSummary):
    description: str | None
    match_evidence: dict[str, Any] | None


class JobList(ApiModel):
    total: int
    items: list[JobSummary]


# ---- Phase 5: review queue, original resume, tips, user decisions ------------------------------------------------
class RankFactor(ApiModel):
    value: float            # 0..1
    points: float
    note: str


class QueueItem(ApiModel):
    job_id: int
    title: str
    company: str | None = None
    location: str | None = None
    work_mode: str
    site: str
    track_tag: str
    status: str
    match_score: float | None = None
    trust_score: int
    date_posted: str | None = None
    rank_score: int
    rank_factors: dict[str, RankFactor]
    apply_url: str | None = None


class ApplyLinks(ApiModel):
    posting_url: str | None = None      # the job page on the site we found it on (LinkedIn / Indeed / Naukri)
    company_url: str | None = None
    site: str


class ResumeInfo(ApiModel):
    profile_id: int | None = None
    label: str | None = None
    track_tag: str | None = None
    version_no: int | None = None
    original_available: bool = False
    download_available: bool = False    # only after you approve the job


class ResumeTip(ApiModel):
    kind: Literal["keywords", "wording", "style", "format"]
    scope: Literal["this_job", "general"]
    text: str


class ApplicationOut(ApiModel):
    job: JobOut
    rank_score: int
    rank_factors: dict[str, RankFactor]
    required_years: float | None = None
    apply: ApplyLinks
    resume: ResumeInfo
    tips: list[ResumeTip]               # advice only: nothing in your resume is ever changed
    next_actions: list[str]


class DecisionOut(ApiModel):
    job_id: int
    status: str
