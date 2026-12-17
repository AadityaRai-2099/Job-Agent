"""Removes contact info from resume text. Pure functions; returns counts, never the removed values.

Order matters: URLs -> emails -> phones -> names (an email contains name tokens; remove it whole first).
All URLs are stripped on purpose: the track schemas have no URL fields and links often embed usernames.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Mapping

from ..pii_guard import name_tokens

_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
_URL = re.compile(r"(?i)\b(?:https?://|ftp://|mailto:|www\.)\S+")
_PROFILE_HOST = re.compile(
    r"(?i)\b(?:[a-z0-9-]+\.)?(?:linkedin|github|gitlab|bitbucket|twitter|x|medium|behance|dribbble|kaggle|leetcode|"
    r"codeforces|codechef|hackerrank|stackoverflow|youtube|instagram|facebook|notion|vercel|netlify|herokuapp)"
    r"\.(?:com|io|app|so|dev|net|org)(?:/\S*)?")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_PHONE_CANDIDATE = re.compile(r"(?<![\w.])\+?\d[\d\s().-]{8,}\d(?!\w)")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\r", "")
    text = _INVISIBLE.sub("", text)
    return re.sub(r"[ \t]+", " ", text)


def _sub(pattern: re.Pattern | str, text: str, flags: int = 0, repl=" ") -> tuple[str, int]:
    new, n = re.subn(pattern, repl, text, flags=flags)
    return new, n


def _url_core(u: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", u.strip().lower()).rstrip("/")


def _phone_pattern(phone: str) -> str | None:
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 7:
        return None
    d = digits[-10:]
    sep = r"[\s().-]{0,3}"
    return r"(?<!\d)(?:\+?\d{1,3}" + sep + r")?(?:0" + sep + r")?" + sep.join(d) + r"(?!\d)"


def _cleanup(text: str) -> str:
    lines = [ln.strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln == "" or re.search(r"\w", ln)]  # drop lines left holding only separators
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def redact(text: str, pii: Mapping[str, Any]) -> tuple[str, dict[str, int]]:
    text = normalize_text(text)
    counts = {"urls": 0, "emails": 0, "phones": 0, "name": 0, "links": 0}

    text, n = _sub(_URL, text); counts["urls"] += n
    text, n = _sub(_PROFILE_HOST, text); counts["urls"] += n

    links = [pii.get(k) for k in ("linkedin_url", "github_url", "portfolio_url")] + list(pii.get("other_links") or [])
    for url in filter(None, links):
        core = _url_core(url)
        text, n = _sub(re.escape(core), text, re.I); counts["links"] += n
        parts = [p for p in core.split("/") if p]
        if len(parts) > 1 and len(parts[-1]) >= 5:  # bare handle, e.g. "@ashaverma42"
            text, n = _sub(rf"(?<!\w)@?{re.escape(parts[-1])}(?!\w)", text, re.I); counts["links"] += n

    if pii.get("email"):
        text, n = _sub(re.escape(pii["email"]), text, re.I); counts["emails"] += n
    text, n = _sub(_EMAIL, text); counts["emails"] += n

    if pii.get("phone") and (pat := _phone_pattern(pii["phone"])):
        text, n = _sub(pat, text); counts["phones"] += n

    def _generic_phone(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if 10 <= len(digits) <= 13:
            counts["phones"] += 1
            return " "
        return m.group(0)

    text = _PHONE_CANDIDATE.sub(_generic_phone, text)

    if name := (pii.get("full_name") or "").strip():
        toks = [t for t in re.split(r"[^\w]+", name) if t]
        if len(toks) >= 2:
            gap = r"[\W_]{1,6}"
            forward = gap.join(re.escape(t) for t in toks)
            backward = gap.join(re.escape(t) for t in reversed(toks))
            for pat in (forward, backward):
                text, n = _sub(rf"(?<!\w){pat}(?!\w)", text, re.I); counts["name"] += n
        for tok in name_tokens(name):
            text, n = _sub(rf"(?<!\w){re.escape(tok)}(?!\w)", text, re.I); counts["name"] += n

    return _cleanup(text), counts


def strip_contacts(text: str) -> str:
    """Remove emails and phone numbers (e.g. recruiter contacts inside job descriptions)."""
    text = _EMAIL.sub(" ", text)
    return _PHONE_CANDIDATE.sub(lambda m: " " if 10 <= len(re.sub(r"\D", "", m.group(0))) <= 13 else m.group(0), text)
