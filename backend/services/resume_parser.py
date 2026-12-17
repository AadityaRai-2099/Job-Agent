"""PDF bytes -> redacted text -> Gemini -> grounded, PII-free, schema-valid JSON.  Nothing is written to disk."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from pydantic import ValidationError

from ..agent.prompts import build_system_prompt, build_user_prompt
from ..config import Settings
from ..pii_guard import find_pii_leaks
from ..resume_schemas import TrackSpec
from . import redaction
from .gemini import LLMClient, LLMError
from .grounding import ground_profile

WORKER = Path(__file__).with_name("pdf_worker.py")
MIN_TEXT_CHARS = 100


class ParseError(Exception):
    def __init__(self, code: str, status: int, message: str, extra: dict | None = None):
        super().__init__(code)
        self.code, self.status, self.message, self.extra = code, status, message, extra or {}


@dataclass
class ParseResult:
    profile: dict
    meta: dict = field(default_factory=dict)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_pdf_bytes(data: bytes, max_bytes: int) -> None:
    if len(data) > max_bytes:
        raise ParseError("too_large", 413, f"File exceeds the {max_bytes // (1024 * 1024)} MB limit")
    if not data.startswith(b"%PDF-"):
        raise ParseError("not_pdf", 415, "Only PDF files are accepted")


_WORKER_ERRORS = {
    "malformed": (422, "The PDF could not be read"),
    "encrypted": (422, "Password-protected PDFs are not supported"),
    "too_many_pages": (422, "The PDF has too many pages"),
    "too_long": (422, "The PDF contains too much text"),
}


def extract_text(data: bytes, max_pages: int, timeout: float) -> tuple[str, int]:
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT") if k in os.environ}  # no secrets reach the worker
    try:
        proc = subprocess.run([sys.executable, "-E", str(WORKER), str(max_pages)], input=data, capture_output=True,
                              timeout=timeout, env=env, cwd=tempfile.gettempdir())
    except subprocess.TimeoutExpired:
        raise ParseError("timeout", 422, "Reading the PDF took too long") from None
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        raise ParseError("malformed", 422, _WORKER_ERRORS["malformed"][1]) from None
    if not out.get("ok"):
        status, msg = _WORKER_ERRORS.get(out.get("error"), _WORKER_ERRORS["malformed"])
        raise ParseError(out.get("error", "malformed"), status, msg)
    return out["text"], out["pages"]


def _strip_fences(raw: str) -> str:
    raw = raw.strip()
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip()


def _error_summary(exc: ValidationError) -> str:
    locs = sorted({".".join(str(p) for p in e["loc"]) + f" ({e['type']})" for e in exc.errors()})
    return "schema validation failed at: " + "; ".join(locs[:12])


def parse_resume(data: bytes, spec: TrackSpec, pii: Mapping[str, Any], llm: LLMClient, settings: Settings) -> ParseResult:
    validate_pdf_bytes(data, settings.max_upload_bytes)
    raw_text, pages = extract_text(data, settings.max_pdf_pages, settings.pdf_timeout_seconds)
    if len(raw_text.strip()) < MIN_TEXT_CHARS:
        raise ParseError("no_text_layer", 422, "No readable text found (scanned/image-only PDFs are not supported yet)")

    text, redactions = redaction.redact(raw_text, pii)
    if leaks := find_pii_leaks({"resume_text": text}, pii, name_parts=True):  # leak check #1: fail closed, no LLM call
        raise ParseError("pii_survived_redaction", 422,
                         "Personal details survived redaction; nothing was sent to Gemini", {"fields": leaks})

    system = build_system_prompt(spec)
    feedback: str | None = None
    leaked_output = False
    attempts = settings.gemini_max_retries + 1
    for attempt in range(1, attempts + 1):
        try:
            raw = llm.generate_json(system, build_user_prompt(spec, text, feedback))
        except LLMError as exc:
            status = 503 if exc.code == "llm_rate_limited" else 502
            raise ParseError(exc.code, status, "The language model request failed") from None

        try:
            obj = json.loads(_strip_fences(raw))
            if not isinstance(obj, dict):
                raise ValueError
        except ValueError:
            feedback = "the reply was not a single valid JSON object"
            continue
        try:
            spec.schema.model_validate(obj)
        except ValidationError as exc:
            feedback = _error_summary(exc)
            continue

        if find_pii_leaks(obj, pii, name_parts=True):  # leak check #2a: the raw model answer itself (before grounding)
            leaked_output, feedback = True, "the output contained personal contact details, which must never appear"
            continue

        grounded, dropped = ground_profile(obj, text)
        try:
            clean = spec.schema.model_validate(grounded).model_dump(mode="json", exclude_none=True)
        except ValidationError as exc:  # grounding removed something required; treat like a bad answer
            feedback = _error_summary(exc)
            continue
        if find_pii_leaks(clean, pii, name_parts=True):  # leak check #2b: after grounding (names the field, never the value)
            leaked_output, feedback = True, "the output contained personal contact details, which must never appear"
            continue

        meta = {"pages": pages, "chars": len(text), "redactions": redactions, "attempts": attempt,
                "dropped_ungrounded": dropped, "model": settings.gemini_model, "track": spec.slug}
        return ParseResult(clean, meta)

    code = "pii_in_output" if leaked_output else "parse_failed"
    raise ParseError(code, 422, "Could not produce a valid, grounded resume profile", {"last_problem": feedback})
