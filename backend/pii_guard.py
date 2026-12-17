"""Fail-closed leak check: does a payload contain any of the user's vault values?

Used before storing a resume profile (Phase 1) and, in Phase 2, before every Gemini call.
Returns the NAMES of leaked fields, never the values.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping


def _strings(obj: Any) -> Iterable[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, Mapping):
        for k, v in obj.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            yield from _strings(v)


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _url_core(u: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", u.strip().lower()).rstrip("/")


# Short list of name tokens that are ordinary English words; matching them alone would cause false alarms.
NAME_TOKEN_STOPLIST = {"will", "mark", "hope", "grace", "rose", "june", "dawn", "faith", "bill"}


def name_tokens(full_name: str) -> list[str]:
    """Individual name parts (>=4 chars, not common words) that should not appear alone either."""
    parts = re.split(r"[^\w]+", full_name.lower())
    return [p for p in parts if len(p) >= 4 and p not in NAME_TOKEN_STOPLIST]


def _handle(u: str) -> str | None:
    parts = [p for p in _url_core(u).split("/") if p]
    return parts[-1] if len(parts) > 1 and len(parts[-1]) >= 5 else None


def find_pii_leaks(payload: Any, pii: Mapping[str, Any], name_parts: bool = False) -> list[str]:
    strings = list(_strings(payload))
    texts = [_text(s) for s in strings]
    digit_blobs = [_digits(s) for s in strings]
    url_texts = [re.sub(r"https?://(www\.)?|www\.", "", t) for t in texts]
    leaks: set[str] = set()

    if (name := _text(pii.get("full_name") or "")) and any(name in t for t in texts):
        leaks.add("full_name")
    elif name_parts and pii.get("full_name"):
        if any(re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", t) for tok in name_tokens(pii["full_name"]) for t in texts):
            leaks.add("full_name")
    if (email := _text(pii.get("email") or "")) and any(email in t for t in texts):
        leaks.add("email")
    phone = _digits(pii.get("phone") or "")
    if len(phone) >= 7:
        needle = phone[-10:]  # tolerate +91 / 0 prefixes and any spacing
        if any(needle in d for d in digit_blobs):
            leaks.add("phone")

    links = {k: pii.get(k) for k in ("linkedin_url", "github_url", "portfolio_url")}
    for i, extra in enumerate(pii.get("other_links") or []):
        links[f"other_links[{i}]"] = extra
    for field, url in links.items():
        if not url:
            continue
        core, handle = _url_core(url), _handle(url)
        if any(core in t for t in url_texts) or (handle and any(handle in t for t in texts)):
            leaks.add(field)
    return sorted(leaks)
