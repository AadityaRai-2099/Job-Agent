"""Runs the JobSpy worker in a subprocess and returns plain dict rows. Nothing about the user (name, email, ...) is sent."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

WORKER = Path(__file__).with_name("job_worker.py")
_PASS_ENV = ("PATH", "SYSTEMROOT", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
             "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE")

Scraper = Callable[[str, dict], list[dict]]  # (site, params) -> rows; raises ScrapeError


class ScrapeError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code  # timeout | blocked_or_throttled | scraper_error | invalid_params


def subprocess_scrape(site: str, params: dict, timeout: float) -> list[dict]:
    payload = json.dumps({"site": site, **params}).encode()
    env = {k: os.environ[k] for k in _PASS_ENV if k in os.environ}  # no app secrets reach the worker
    try:
        proc = subprocess.run([sys.executable, "-E", str(WORKER)], input=payload, capture_output=True,
                              timeout=timeout, env=env, cwd=tempfile.gettempdir())
    except subprocess.TimeoutExpired:
        raise ScrapeError("timeout") from None
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        raise ScrapeError("scraper_error") from None
    if not out.get("ok"):
        raise ScrapeError(out.get("error", "scraper_error"))
    rows = out.get("rows") or []
    if not rows and out.get("site_error"):
        raise ScrapeError(out["site_error"])
    return rows


def make_subprocess_scraper(timeout_seconds: int) -> Scraper:
    return lambda site, params: subprocess_scrape(site, params, timeout_seconds)
