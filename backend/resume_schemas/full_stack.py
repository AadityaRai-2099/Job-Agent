from __future__ import annotations

from typing import Annotated

from pydantic import Field

from ._common import Bullets, Education, Experience, Medium, Short, Strict, Tags


class FullStackProject(Strict):
    name: Short
    summary: Medium | None = None
    frontend_stack: Tags = []
    backend_stack: Tags = []
    databases: Tags = []
    deployment: Tags = []
    bullets: Bullets = []


class FullStackSkills(Strict):
    languages: Tags = []
    frontend: Tags = []
    backend: Tags = []
    databases: Tags = []
    devops_cloud: Tags = []
    testing: Tags = []


class FullStackProfile(Strict):
    """Full-stack track. Pulls end-to-end delivery signals (API, data, deployment)."""
    summary: Medium | None = None
    education: Annotated[list[Education], Field(max_length=6)] = []
    experience: Annotated[list[Experience], Field(max_length=10)] = []
    projects: Annotated[list[FullStackProject], Field(max_length=12)] = []
    skills: FullStackSkills = FullStackSkills()
    certifications: Annotated[list[Short], Field(max_length=10)] = []
