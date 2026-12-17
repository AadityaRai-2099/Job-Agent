"""Helpers: fake scraped rows, a fake scraper, and a raw jobs-table insert."""
from backend import database as db
from backend.services.job_scraper import ScrapeError

GOOD_DESC = ("<p>We build computer vision systems for retail analytics.</p> " + "Responsibilities include training models and evaluating them carefully. " * 4
             + "Contact hr@acme-labs.com or +91 98765 12345 for questions.")


def good_row(i, site="indeed", **kw):
    row = {"site": site, "job_url": f"https://jobs.example.org/{site}/{i}", "title": f"ML Intern {i}", "company": f"Acme {i} Labs",
           "location": "Chennai, Tamil Nadu, IN", "date_posted": f"2026-12-{(i % 28) + 1:02d}", "job_type": "internship",
           "interval": "monthly", "min_amount": 15000.0, "max_amount": 25000.0, "currency": "INR", "is_remote": False,
           "description": GOOD_DESC, "company_url": "https://acme.example", "skills": "python, pytorch", "work_from_home_type": None}
    row.update(kw)
    return row


def scam_row(i, site="indeed", **kw):
    row = good_row(i, site, title=f"Easy Data Entry {i}", company="Confidential", company_url=None,
                   description="Urgent hiring! Pay a registration fee of Rs 500 to confirm your seat. WhatsApp us now. No interview.")
    row.update(kw)
    return row


class FakeScraper:
    """make_row(site, i) -> dict. `available[site]` rows exist per site; `errors[site]` raises ScrapeError."""

    def __init__(self, make_row=good_row, available=100, errors=None):
        self.make_row, self.errors, self.calls = make_row, errors or {}, []
        self.available = available if isinstance(available, dict) else {s: available for s in ("linkedin", "indeed", "naukri")}

    def __call__(self, site, params):
        self.calls.append((site, dict(params)))
        if site in self.errors:
            raise ScrapeError(self.errors[site])
        start = params["offset"]
        stop = min(start + params["results_wanted"], self.available.get(site, 0))
        if self.make_row is good_row:  # default rows are distinct per site; same-job-on-two-sites tests pass their own make_row
            return [good_row(i, site, title=f"ML Intern {site} {i}", company=f"Acme {site} {i} Labs") for i in range(start, stop)]
        return [self.make_row(site, i) for i in range(start, stop)]


def insert_job(conn, user_id, **kw):
    d = dict(track_tag="ai_ml", site="indeed", job_hash="h", title="ML Intern", job_url="https://x.example/1",
             trust_score=5, trust_checks="{}", status="discovered")
    d.update(kw)
    ts = db.now_iso()
    cols = list(d)
    conn.execute(f"insert into jobs(user_id, {', '.join(cols)}, created_at, updated_at) values (?, {', '.join('?' for _ in cols)}, ?, ?)",
                 (user_id, *[d[c] for c in cols], ts, ts))
    conn.commit()
