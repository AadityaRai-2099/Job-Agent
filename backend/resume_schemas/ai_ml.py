from __future__ import annotations

from typing import Annotated

from pydantic import Field

from ._common import Bullets, Education, Experience, Medium, Short, Strict, Tags, Period


class MLProject(Strict):
    name: Short
    summary: Medium | None = None
    models_and_methods: Tags = []
    datasets: Tags = []
    frameworks: Tags = []
    metrics: Bullets = []
    bullets: Bullets = []


class Publication(Strict):
    title: Short
    venue: Short | None = None
    year: Period | None = None


class Competition(Strict):
    name: Short
    result: Short | None = None
    year: Period | None = None


class AIMLSkills(Strict):
    languages: Tags = []
    ml_frameworks: Tags = []
    mlops_tools: Tags = []
    data_tools: Tags = []
    math_stats: Tags = []


class AIMLProfile(Strict):
    """AI/ML track. Pulls research/modeling signals; has no UI or design fields."""
    summary: Medium | None = None
    education: Annotated[list[Education], Field(max_length=6)] = []
    experience: Annotated[list[Experience], Field(max_length=10)] = []
    projects: Annotated[list[MLProject], Field(max_length=12)] = []
    publications: Annotated[list[Publication], Field(max_length=10)] = []
    competitions: Annotated[list[Competition], Field(max_length=10)] = []
    skills: AIMLSkills = AIMLSkills()
    certifications: Annotated[list[Short], Field(max_length=10)] = []
