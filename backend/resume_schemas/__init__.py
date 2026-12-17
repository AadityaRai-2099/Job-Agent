"""Track registry. One track = one Pydantic schema + one PyMuPDF extraction config (consumed in Phase 2).

A resume_profiles row is validated by exactly the schema registered for its track_tag; tracks never share data.
"""
from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from .ai_ml import AIMLProfile
from .cybersecurity import CybersecurityProfile
from .frontend_web import FrontendWebProfile
from .full_stack import FullStackProfile


@dataclass(frozen=True)
class TrackSpec:
    slug: str
    label: str
    description: str
    schema: type[BaseModel]
    # Phase 2 (PyMuPDF): heading aliases to locate each section, and terms to prioritize when pulling content.
    section_aliases: dict[str, tuple[str, ...]]
    focus_keywords: tuple[str, ...]
    schema_version: str = "1"  # bump when the schema changes; stored on every resume version


_COMMON_ALIASES = {
    "summary": ("summary", "profile", "objective", "about"),
    "education": ("education", "academics", "qualifications"),
    "experience": ("experience", "work experience", "internships", "employment"),
    "certifications": ("certifications", "certificates", "courses"),
}

TRACKS: dict[str, TrackSpec] = {
    "ai_ml": TrackSpec(
        slug="ai_ml", label="AI / ML Engineer",
        description="Modeling, data and research-oriented roles.",
        schema=AIMLProfile,
        section_aliases={**_COMMON_ALIASES,
                         "projects": ("projects", "ml projects", "research projects"),
                         "publications": ("publications", "papers", "research"),
                         "competitions": ("competitions", "kaggle", "hackathons"),
                         "skills": ("skills", "technical skills")},
        focus_keywords=("pytorch", "tensorflow", "scikit-learn", "nlp", "computer vision", "mlops", "llm", "pandas"),
    ),
    "frontend_web": TrackSpec(
        slug="frontend_web", label="Frontend / Web Design",
        description="UI engineering and web design roles.",
        schema=FrontendWebProfile,
        section_aliases={**_COMMON_ALIASES,
                         "projects": ("projects", "web projects", "design projects"),
                         "skills": ("skills", "technical skills", "design skills")},
        focus_keywords=("react", "typescript", "css", "tailwind", "figma", "accessibility", "animation", "responsive"),
    ),
    "full_stack": TrackSpec(
        slug="full_stack", label="Full-Stack Developer",
        description="End-to-end web application roles.",
        schema=FullStackProfile,
        section_aliases={**_COMMON_ALIASES,
                         "projects": ("projects", "full-stack projects", "applications"),
                         "skills": ("skills", "technical skills")},
        focus_keywords=("node.js", "react", "rest api", "postgresql", "docker", "aws", "typescript", "sql"),
    ),
    "cybersecurity": TrackSpec(
        slug="cybersecurity", label="Cybersecurity",
        description="Security analyst, pentesting and secure-engineering roles.",
        schema=CybersecurityProfile,
        section_aliases={**_COMMON_ALIASES,
                         "projects": ("projects", "security projects", "labs"),
                         "ctfs_and_programs": ("ctf", "ctfs", "competitions", "bug bounty"),
                         "disclosures": ("disclosures", "cves", "bug bounty"),
                         "skills": ("skills", "technical skills", "tools")},
        focus_keywords=("owasp", "burp suite", "nmap", "wireshark", "metasploit", "siem", "penetration testing", "mitre att&ck"),
    ),
}


def get_track(slug: str) -> TrackSpec:
    try:
        return TRACKS[slug]
    except KeyError as exc:
        raise KeyError(f"Unknown track '{slug}'. Known: {', '.join(TRACKS)}") from exc
