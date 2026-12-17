"""Manual live smoke test: scrape a few real listings from ONE site and show what came back (nothing is saved).

  python scripts/try_scrape.py indeed "machine learning intern" Chennai --type internship --results 5
Use it to see what each site actually returns (salary? description?) and how the trust checks score real postings.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services.job_pipeline import evaluate  # noqa: E402
from backend.services.job_scraper import ScrapeError, subprocess_scrape  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("site", choices=["linkedin", "indeed", "naukri"])
ap.add_argument("term")
ap.add_argument("location")
ap.add_argument("--type", default="internship", choices=["internship", "fulltime", "parttime", "contract"])
ap.add_argument("--country", default="india")
ap.add_argument("--results", type=int, default=5)
ap.add_argument("--days", type=int, default=14)
ap.add_argument("--timeout", type=int, default=240)
a = ap.parse_args()

params = {"search_term": a.term, "location": a.location, "country": a.country, "job_type": a.type, "is_remote": False,
          "hours_old": a.days * 24, "results_wanted": a.results, "offset": 0}
try:
    rows = subprocess_scrape(a.site, params, a.timeout)
except ScrapeError as exc:
    sys.exit(f"{a.site}: scrape failed ({exc.code}). Blocked/throttled is normal for LinkedIn; wait and retry, or try another site.")

profile = {"job_type": a.type, "work_modes": ["remote", "hybrid", "onsite"], "min_stipend_monthly": None, "currency": "INR"}
ev = evaluate(rows, profile, set(), 0)  # min trust 0 so nothing is hidden: you see every score
print(f"{a.site}: {len(rows)} rows returned, {len(ev.frame)} usable")
have = Counter()
for _, r in ev.frame.iterrows():
    have["salary"] += r["has_salary"]; have["description"] += bool(r["description"]); have["company_url"] += bool(r["company_url"])
    print(f"  trust {r['trust_score']}/5  {r['work_mode']:<8} {str(r['title'])[:42]:<42} | {str(r['company'])[:24]:<24} | flags={r['risk_flags']}")
print("fields present:", dict(have), "| check failures:", {k: dict(v) for k, v in ev.check_failures.items()})
