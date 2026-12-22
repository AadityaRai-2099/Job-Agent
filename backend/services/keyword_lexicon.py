"""Hand-maintained keyword lexicon for advice-only resume tips (Phase 5).

canonical spelling -> aliases. This is the ONLY place where two different spellings are declared "the same skill".
Deliberately NOT aliases: Java / JavaScript, C / C++ / C#, Angular / AngularJS, SQL / MySQL / PostgreSQL.
To teach the tip detector a new term, add a line here; nothing else changes.

Matching rules (see resume_tips.py):
- A term is found in free text on word boundaries, case-insensitively ...
- ... except terms in STRICT_CASE, which are ordinary English words or 2-letter abbreviations ("react", "express",
  "ML"), and only count when written exactly as listed.
"""
from __future__ import annotations

import re

LEXICON: dict[str, tuple[str, ...]] = {
    # languages
    "Python": ("Python3",), "Java": (), "JavaScript": ("JS", "ECMAScript"), "TypeScript": ("TS",),
    "C++": ("CPP",), "C#": ("CSharp",), "Golang": (), "Rust": (), "Kotlin": (), "Swift": (), "PHP": (),
    "Ruby": (), "Bash": ("Shell scripting",), "SQL": (), "HTML": ("HTML5",), "CSS": ("CSS3",), "MATLAB": (),
    # web / backend
    "React": ("React.js", "ReactJS"), "Next.js": ("NextJS",), "Vue.js": ("Vue", "VueJS"), "Angular": (),
    "Node.js": ("NodeJS", "Node JS", "Node"), "Express.js": ("ExpressJS", "Express"), "Django": (), "Flask": (),
    "FastAPI": (), "Spring Boot": ("Springboot",), "Tailwind CSS": ("Tailwind", "TailwindCSS"),
    "Redux": (), "GraphQL": (), "REST API": ("RESTful API", "REST APIs", "RESTful APIs", "REST"),
    "WebSockets": ("WebSocket",), "Webpack": (), "Vite": (), "Jest": (), "Cypress": (), "Playwright": (),
    # data / infra
    "PostgreSQL": ("Postgres",), "MySQL": (), "MongoDB": ("Mongo",), "SQLite": (), "Redis": (), "Kafka": ("Apache Kafka",),
    "Elasticsearch": ("Elastic Search",), "Docker": (), "Kubernetes": ("K8s",), "Terraform": (), "Git": (), "GitHub": (),
    "Linux": (), "AWS": ("Amazon Web Services",), "GCP": ("Google Cloud Platform", "Google Cloud"), "Azure": ("Microsoft Azure",),
    "CI/CD": ("CI CD", "CICD"), "Jenkins": (), "GitHub Actions": (), "Nginx": (),
    # ML / data
    "Machine Learning": ("ML",), "Deep Learning": ("DL",), "Natural Language Processing": ("NLP",),
    "Computer Vision": ("CV",), "Large Language Models": ("LLM", "LLMs", "Large Language Model"),
    "Generative AI": ("GenAI", "Gen AI"), "Artificial Intelligence": ("AI",), "PyTorch": ("Torch",),
    "TensorFlow": ("Tensorflow",), "Keras": (), "scikit-learn": ("sklearn", "scikit learn"), "Pandas": (),
    "NumPy": ("Numpy",), "Hugging Face": ("HuggingFace",), "LangChain": (), "OpenCV": (), "XGBoost": (),
    "MLOps": ("ML Ops",), "MLflow": (), "Spark": ("Apache Spark", "PySpark"), "Tableau": (), "Power BI": ("PowerBI",),
    "RAG": ("Retrieval-Augmented Generation", "Retrieval Augmented Generation"),
    # security
    "Burp Suite": ("Burp",), "Nmap": (), "Wireshark": (), "Metasploit": (), "Kali Linux": ("Kali",),
    "OWASP Top 10": ("OWASP",), "MITRE ATT&CK": ("MITRE ATTACK",), "SIEM": (), "Splunk": (), "Wazuh": (),
    "Penetration Testing": ("Pentesting", "Pen Testing", "PenTest"), "Vulnerability Assessment": (),
    "Incident Response": (), "Threat Modeling": ("Threat Modelling",), "Cryptography": (),
    # design / process
    "Figma": (), "Adobe XD": (), "Responsive Design": ("Responsive Web Design",), "Accessibility": ("a11y",),
    "Agile": (), "Scrum": (), "Jira": (), "Unit Testing": (), "Microservices": ("Microservice",),
    "Object-Oriented Programming": ("OOP", "Object Oriented Programming"), "Data Structures": (), "Algorithms": (),
}

# Only counted when written exactly like this (ordinary words or very short abbreviations).
STRICT_CASE: frozenset[str] = frozenset({
    "React", "Express", "Express.js", "Spark", "Swift", "Rust", "Ruby", "Flask", "Django", "Node", "Torch", "Kali", "Burp",
    "Vite", "Mongo", "REST", "CV", "AI", "ML", "DL", "JS", "TS", "CPP", "DL", "Git", "Jest", "Scrum", "Agile", "Algorithms",
    "Accessibility", "Cryptography", "Responsive Design",
})
_NON_ALNUM = re.compile(r"[^a-z0-9+#]")


def norm(text: str) -> str:
    """Comparison key: case, spaces, dots, hyphens and slashes are ignored. 'Node.js' == 'nodejs' == 'NODE JS'."""
    return _NON_ALNUM.sub("", text.casefold())


def _build_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for canon, aliases in LEXICON.items():
        for form in (canon, *aliases):
            key = norm(form)
            if index.setdefault(key, canon) != canon:
                raise ValueError(f"lexicon collision: {form!r} is claimed by {index[key]!r} and {canon!r}")
    return index


NORM_TO_CANON: dict[str, str] = _build_index()


def forms(canon: str) -> tuple[str, ...]:
    return (canon, *LEXICON[canon])


def pattern_for(form: str) -> re.Pattern[str]:
    flags = 0 if form in STRICT_CASE else re.IGNORECASE
    return re.compile(r"(?<![A-Za-z0-9+#])" + re.escape(form) + r"(?![A-Za-z0-9+#])", flags)


_PATTERNS: dict[str, list[re.Pattern[str]]] = {c: [pattern_for(f) for f in forms(c)] for c in LEXICON}


def canon_in_text(text: str) -> dict[str, str]:
    """{canonical term: the spelling as written in text} for every lexicon skill mentioned in `text`."""
    found: dict[str, str] = {}
    for canon, patterns in _PATTERNS.items():
        for pat in patterns:
            m = pat.search(text)
            if m:
                found[canon] = m.group(0)
                break
    return found
