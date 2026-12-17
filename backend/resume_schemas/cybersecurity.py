from __future__ import annotations

from typing import Annotated

from pydantic import Field

from ._common import Bullets, Education, Experience, Medium, Period, Short, Strict, Tags


class SecurityProject(Strict):
    name: Short
    summary: Medium | None = None
    tools: Tags = []
    vulnerability_classes: Tags = []
    standards_referenced: Tags = []
    bullets: Bullets = []


class CTFOrProgram(Strict):
    name: Short
    result: Short | None = None
    year: Period | None = None


class Disclosure(Strict):
    title: Short
    platform: Short | None = None
    year: Period | None = None


class SecuritySkills(Strict):
    languages: Tags = []
    security_tools: Tags = []
    domains: Tags = []
    frameworks_standards: Tags = []
    platforms_os: Tags = []


class CybersecurityProfile(Strict):
    """Cybersecurity track. Pulls tools, certifications, CTFs and standards; has no ML or UI fields."""
    summary: Medium | None = None
    education: Annotated[list[Education], Field(max_length=6)] = []
    experience: Annotated[list[Experience], Field(max_length=10)] = []
    projects: Annotated[list[SecurityProject], Field(max_length=12)] = []
    ctfs_and_programs: Annotated[list[CTFOrProgram], Field(max_length=10)] = []
    disclosures: Annotated[list[Disclosure], Field(max_length=10)] = []
    skills: SecuritySkills = SecuritySkills()
    certifications: Annotated[list[Short], Field(max_length=15)] = []
