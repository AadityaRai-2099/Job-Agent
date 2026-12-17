"""Standalone JobSpy runner, executed in a SEPARATE PROCESS (killable on timeout, memory-capped, no app secrets).

stdin : one JSON object {site, search_term, location, country, job_type, is_remote, hours_old, results_wanted, offset}
stdout: one JSON object {ok, rows, site_error} or {ok: false, error}
"""
import json
import sys

ALLOWED_SITES = {"linkedin", "indeed", "naukri"}
ALLOWED_JOB_TYPES = {"internship", "fulltime", "parttime", "contract"}
ALLOWED_COUNTRIES = {"india", "usa", "uk", "canada", "australia", "singapore", "germany"}


def build_kwargs(p: dict) -> dict:
    """Validate the payload and return keyword arguments for jobspy.scrape_jobs. Pure, so it is unit-tested."""
    def text(key, limit=80):
        v = p.get(key)
        if not isinstance(v, str) or not 1 <= len(v.strip()) <= limit:
            raise ValueError(f"bad {key}")
        return v.strip()

    def integer(key, lo, hi):
        v = p.get(key)
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f"bad {key}")
        return v

    if p.get("site") not in ALLOWED_SITES:
        raise ValueError("bad site")
    if p.get("job_type") not in ALLOWED_JOB_TYPES:
        raise ValueError("bad job_type")
    if p.get("country") not in ALLOWED_COUNTRIES:
        raise ValueError("bad country")
    if not isinstance(p.get("is_remote"), bool):
        raise ValueError("bad is_remote")
    return {
        "site_name": [p["site"]], "search_term": text("search_term", 60), "location": text("location"),
        "distance": 50, "is_remote": p["is_remote"], "job_type": p["job_type"],
        "results_wanted": integer("results_wanted", 1, 100), "country_indeed": p["country"],
        "hours_old": integer("hours_old", 1, 720), "offset": integer("offset", 0, 2000),
        "fetch_description": True, "description_format": "markdown", "verbose": 0,
    }


def _classify(message: str) -> str:
    m = message.lower()
    return "blocked_or_throttled" if any(t in m for t in ("429", "403", "forbidden", "captcha", "blocked", "too many")) else "scraper_error"


def _emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, default=str))
    sys.stdout.flush()


def main() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))  # POSIX only
    except Exception:  # noqa: BLE001
        pass
    try:
        kwargs = build_kwargs(json.loads(sys.stdin.read()))
    except Exception:  # noqa: BLE001
        return _emit({"ok": False, "error": "invalid_params"})
    try:
        from jobspy import scrape_jobs
        df = scrape_jobs(**kwargs)
        rows = json.loads(df.to_json(orient="records", date_format="iso", default_handler=str))
        errors = df.attrs.get("errors") or {}
        site_error = _classify(" ".join(str(v) for v in errors.values())) if errors else None
        _emit({"ok": True, "rows": rows, "site_error": site_error})
    except Exception as exc:  # noqa: BLE001
        _emit({"ok": False, "error": _classify(str(exc))})


if __name__ == "__main__":
    main()
