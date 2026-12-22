"""Advice-only resume tips for one job (Phase 5). NOTHING here edits a resume: it reads the confirmed, PII-free profile
and returns sentences for the user to read. The file the user downloads is always their original upload.

Categories: keywords (what the post asks for that the resume does not say), wording (spelling that differs from the post),
style (how the content reads), format (general ATS layout advice; the PDF itself is not inspected).
"""
from __future__ import annotations

import re
from typing import Any

from ..resume_schemas import TRACKS
from .keyword_lexicon import LEXICON, NORM_TO_CANON, canon_in_text, norm, pattern_for

MAX_JD_CHARS = 20_000
MAX_LISTED_SKILLS = 30
MAX_TAG_LEN = 60
MAX_TIPS_PER_KIND = 8
_SENTENCE_LIMIT = 60


def _field_names() -> tuple[frozenset[str], frozenset[str]]:
    """(tag fields, sentence fields) taken from the track schemas: short-string lists are tags, long ones are sentences."""
    tags: set[str] = set()
    sentences: set[str] = {"summary"}

    def walk(node: dict, defs: dict, key: str | None) -> None:
        if "$ref" in node:
            node = defs[node["$ref"].split("/")[-1]]
        if node.get("type") == "object":
            for k, v in node.get("properties", {}).items():
                walk(v, defs, k)
        elif node.get("type") == "array":
            item = node.get("items", {})
            if "$ref" in item:
                item = defs[item["$ref"].split("/")[-1]]
            if item.get("type") == "string" and key:
                if (item.get("maxLength") or 0) <= _SENTENCE_LIMIT:
                    tags.add(key)
                elif key != "certifications":
                    sentences.add(key)
            else:
                walk(item, defs, key)

    for spec in TRACKS.values():
        schema = spec.schema.model_json_schema()
        walk(schema, schema.get("$defs", {}), None)
    return frozenset(tags), frozenset(sentences)


TAG_FIELDS, SENTENCE_FIELDS = _field_names()


def _strings(node: Any, key: str | None = None):
    """Yield (field name, string) for every string leaf."""
    if isinstance(node, str):
        yield key, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _strings(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v, key)


def job_keywords(title: str | None, description: str | None, listed_skills: list[str] | None) -> list[tuple[str, bool]]:
    """[(term, in_lexicon)] the job asks for: lexicon skills found in the post, plus the post's own listed skills."""
    text = f"{title or ''}\n{(description or '')[:MAX_JD_CHARS]}"
    found: dict[str, bool] = {c: True for c in canon_in_text(text)}
    for raw in (listed_skills or [])[:MAX_LISTED_SKILLS]:
        phrase = str(raw).strip()
        if not phrase or len(phrase) > MAX_TAG_LEN:
            continue
        canon = NORM_TO_CANON.get(norm(phrase))
        if canon:
            found.setdefault(canon, True)
        elif not any(norm(t) == norm(phrase) for t in found):
            found[phrase] = False
    return list(found.items())


def _says(term: str, in_lexicon: bool, resume_text: str) -> bool:
    return term in canon_in_text(resume_text) if in_lexicon else bool(pattern_for(term).search(resume_text))


def _tip(kind: str, text: str, scope: str = "this_job") -> dict:
    return {"kind": kind, "scope": scope, "text": text}


_FORMAT_TIPS = (
    "Keep one column with plain section headings (Summary, Education, Experience, Projects, Skills). Tables, text boxes, icons and "
    "multi-column layouts are the most common reason an ATS scrambles a resume.",
    "Save it as a text-based PDF exported from Word or Google Docs, not a scanned image or a screenshot, so the text can be read.",
    "Use a standard font and put contact details in the page body, not in a header or footer, which some systems skip.",
    "Use the same date format throughout, and keep a student resume to one or two pages.",
)


def resume_tips(profile: dict, title: str | None, description: str | None, listed_skills: list[str] | None) -> list[dict]:
    tips: list[dict] = []
    leaves = list(_strings(profile))
    resume_text = "\n".join(s for _, s in leaves)
    keywords = job_keywords(title, description, listed_skills)

    # keywords: what the post asks for that the resume does not say
    missing = [t for t, lex in keywords if not _says(t, lex, resume_text)]
    for term in missing[:MAX_TIPS_PER_KIND]:
        tips.append(_tip("keywords", f'The post asks for "{term}", which your resume does not mention. '
                                     "Add it only if it is true for you."))
    if len(missing) > MAX_TIPS_PER_KIND:
        tips.append(_tip("keywords", f"{len(missing) - MAX_TIPS_PER_KIND} more skills in the post are not on your resume."))

    # wording: a skill you do have, spelled differently from the post
    wanted = {t for t, lex in keywords if lex}
    seen: set[str] = set()
    for key, text in leaves:
        canon = NORM_TO_CANON.get(norm(text)) if key in TAG_FIELDS else None
        if not canon or canon not in wanted or text == canon or text in seen:
            continue
        seen.add(text)
        if norm(text) == norm(canon):
            tips.append(_tip("wording", f'Your resume writes "{text}"; the post writes "{canon}". Using the post\'s spelling helps keyword search.'))
        else:
            tips.append(_tip("wording", f'Your resume writes "{text}"; the post says "{canon}". Consider writing both, e.g. "{canon} ({text})".'))
    sentence_hits: list[str] = []
    for key, text in leaves:
        if key in SENTENCE_FIELDS:
            for canon in (c for c in wanted if re.fullmatch(r"[A-Za-z][A-Za-z0-9.+#-]*", c) and differs_only_in_case(c, text)):
                sentence_hits.append(canon)
    for canon in dict.fromkeys(sentence_hits):
        tips.append(_tip("wording", f'In your sentences, write the skill as "{canon}" (capitalised the way the post does).'))

    # style: how the content reads
    if not profile.get("summary"):
        tips.append(_tip("style", "There is no summary. Two lines on what you are aiming for can help a reader place you quickly.", "general"))
    bullets = [t for k, t in leaves if k == "bullets"]
    long_ones = [b for b in bullets if len(b) > 220]
    if long_ones:
        tips.append(_tip("style", f"{len(long_ones)} bullet(s) run over 220 characters. Shorter, one-idea bullets are easier to scan.", "general"))
    flat = [b for b in bullets if not re.search(r"\d", b)]
    if bullets and len(flat) >= max(2, len(bullets) // 2):
        tips.append(_tip("style", f"{len(flat)} of {len(bullets)} bullets contain no numbers. Where you truly have them, "
                                  "add results such as counts, sizes or time saved.", "general"))
    empty = [e for e in profile.get("experience") or [] if not e.get("bullets")]
    if empty:
        tips.append(_tip("style", f"{len(empty)} experience entr{'y has' if len(empty) == 1 else 'ies have'} no bullets describing what you did.", "general"))
    skills = profile.get("skills") or {}
    if sum(len(v) for v in skills.values() if isinstance(v, list)) < 5:
        tips.append(_tip("style", "The skills section is short. List the tools you have actually used.", "general"))

    tips += [_tip("format", t, "general") for t in _FORMAT_TIPS]
    return tips


def differs_only_in_case(canon: str, text: str) -> bool:
    """True when `text` holds `canon` in a different casing than the canonical one (case-only difference)."""
    pat = pattern_for(canon)
    if not pat.flags & re.IGNORECASE:
        return False
    return any(m.group(0) != canon for m in pat.finditer(text))
