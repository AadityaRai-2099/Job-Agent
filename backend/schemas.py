"""API request/response models (separate from the per-track resume schemas)."""
from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, StringConstraints, field_validator

MIN_PASSWORD_LENGTH = 12


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(ApiModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")]
    password: Annotated[str, StringConstraints(min_length=MIN_PASSWORD_LENGTH, max_length=128)]


class LoginRequest(ApiModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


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
