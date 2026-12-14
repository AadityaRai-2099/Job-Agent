from __future__ import annotations

from typing import Annotated

from pydantic import Field

from ._common import Bullets, Education, Experience, Medium, Short, Strict, Tags


class FrontendProject(Strict):
    name: Short
    summary: Medium | None = None
    ui_stack: Tags = []
    design_tools: Tags = []
    accessibility_and_performance: Bullets = []
    bullets: Bullets = []


class FrontendSkills(Strict):
    languages: Tags = []
    frameworks_libraries: Tags = []
    styling_animation: Tags = []
    design_tools: Tags = []
    testing_tooling: Tags = []
    build_tools: Tags = []


class FrontendWebProfile(Strict):
    """Frontend / web design track. Pulls UI, design and web-performance signals; has no ML fields."""
    summary: Medium | None = None
    education: Annotated[list[Education], Field(max_length=6)] = []
    experience: Annotated[list[Experience], Field(max_length=10)] = []
    projects: Annotated[list[FrontendProject], Field(max_length=12)] = []
    skills: FrontendSkills = FrontendSkills()
    certifications: Annotated[list[Short], Field(max_length=10)] = []
