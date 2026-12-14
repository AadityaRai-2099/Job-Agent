"""Building blocks only. Each track composes its OWN top-level model; no track imports another track."""
from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Strict(BaseModel):
    # extra="forbid": unknown fields (including name/email/phone/links) are rejected, not silently kept.
    model_config = ConfigDict(extra="forbid")


Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Medium = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
Bullet = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Period = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]

Tags = Annotated[list[Tag], Field(max_length=40)]
Bullets = Annotated[list[Bullet], Field(max_length=12)]


class Education(Strict):
    institution: Short
    degree: Short
    field_of_study: Short | None = None
    start: Period | None = None
    end: Period | None = None
    grade: Short | None = None


class Experience(Strict):
    role: Short
    organization: Short
    location: Short | None = None
    start: Period | None = None
    end: Period | None = None
    bullets: Bullets = []
