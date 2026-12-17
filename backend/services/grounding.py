"""Grounding check: nothing in the parsed JSON may be absent from the (redacted) source text.

Ungrounded list items / optional fields are dropped and reported by path (never by value). An entry whose
identity field (role, organization, institution, degree, name, title) is ungrounded is dropped whole.
The rules are deliberately simple and strict; they are the knobs to tune after seeing real parse output.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

IDENTITY = {"role", "organization", "institution", "degree", "name", "title"}
PERIOD = {"start", "end", "year"}
FREE_TEXT_KEYS = {"summary"}
OVERLAP_THRESHOLD = 0.7
_STOP = {"the", "and", "for", "with", "that", "this", "from", "into", "using", "used", "was", "were", "has", "have",
         "its", "our", "their", "over", "also", "than", "then", "such", "per", "via", "are", "but", "not"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+#]+", " ", s)).strip()


def numbers(s: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", s.replace(",", "")))


class _DropEntry(Exception):
    pass


def ground_profile(profile: dict, source_text: str) -> tuple[dict, list[str]]:
    padded = f" {norm(source_text)} "
    src_words = set(padded.split())
    src_nums = numbers(source_text)
    dropped: list[str] = []

    def substring_ok(s: str) -> bool:
        n = norm(s)
        return bool(n) and f" {n} " in padded

    def numeric_ok(s: str) -> bool:
        return numbers(s) <= src_nums

    def overlap_ok(s: str, threshold: float = OVERLAP_THRESHOLD) -> bool:
        words = [w for w in norm(s).split() if len(w) >= 3 and w not in _STOP and not w.isdigit()]
        if not numeric_ok(s):
            return False
        return not words or sum(w in src_words for w in words) / len(words) >= threshold

    def scalar_ok(key: str, value: str) -> bool:
        if key in PERIOD:
            return numeric_ok(value)
        if key in FREE_TEXT_KEYS:
            return overlap_ok(value)
        return substring_ok(value)

    def list_item_ok(key: str, value: str) -> bool:
        if key == "bullets":
            return overlap_ok(value)
        if key == "metrics":
            return overlap_ok(value, 0.5)
        return substring_ok(value)

    def walk(obj: dict, path: str) -> dict:
        out: dict[str, Any] = {}
        for key, val in obj.items():
            here = f"{path}.{key}" if path else key
            if isinstance(val, str):
                if scalar_ok(key, val):
                    out[key] = val
                elif key in IDENTITY:
                    raise _DropEntry(here)
                else:
                    dropped.append(here)
            elif isinstance(val, list):
                items: list[Any] = []
                for i, item in enumerate(val):
                    ipath = f"{here}[{i}]"
                    if isinstance(item, str):
                        if list_item_ok(key, item):
                            items.append(item)
                        else:
                            dropped.append(ipath)
                    elif isinstance(item, dict):
                        try:
                            items.append(walk(item, ipath))
                        except _DropEntry as exc:
                            dropped.append(f"{ipath} (ungrounded {str(exc).rsplit('.', 1)[-1]})")
                out[key] = items
            elif isinstance(val, dict):
                out[key] = walk(val, here)
            else:
                out[key] = val
        return out

    return walk(profile, ""), dropped
