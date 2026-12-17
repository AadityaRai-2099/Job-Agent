import inspect

import pytest

from backend.schemas import CountryId, SiteId
from backend.services import job_worker
from backend.services.job_scraper import ScrapeError, subprocess_scrape
from typing import get_args

OK = {"site": "indeed", "search_term": "ml intern", "location": "Chennai", "country": "india", "job_type": "internship",
      "is_remote": False, "hours_old": 336, "results_wanted": 34, "offset": 0}


def test_kwargs_for_a_valid_payload():
    k = job_worker.build_kwargs(OK)
    assert k["site_name"] == ["indeed"] and k["country_indeed"] == "india" and k["fetch_description"] is True and k["results_wanted"] == 34


@pytest.mark.parametrize("patch", [{"site": "glassdoor"}, {"site": "https://evil.example"}, {"job_type": "volunteer"}, {"country": "atlantis"},
                                   {"search_term": ""}, {"search_term": "x" * 61}, {"location": None}, {"is_remote": "yes"}, {"results_wanted": 0},
                                   {"results_wanted": 101}, {"results_wanted": True}, {"hours_old": 0}, {"hours_old": 9999}, {"offset": -1}])
def test_invalid_payloads_rejected(patch):
    with pytest.raises(ValueError):
        job_worker.build_kwargs({**OK, **patch})


def test_our_arguments_match_the_pinned_jobspy_api():
    """Guards against library drift: every kwarg we send must exist in scrape_jobs, and our enums must be valid for it."""
    import jobspy
    from jobspy.model import JobType, Site
    sig = inspect.signature(jobspy.scrape_jobs)
    sig.bind(**job_worker.build_kwargs(OK))                       # raises TypeError on any unknown/misnamed argument
    assert job_worker.ALLOWED_SITES <= {s.value for s in Site}
    assert job_worker.ALLOWED_JOB_TYPES <= {j.value for j in JobType}
    assert set(get_args(SiteId)) == job_worker.ALLOWED_SITES and set(get_args(CountryId)) == job_worker.ALLOWED_COUNTRIES


def test_allowed_countries_exist_in_jobspy():
    from jobspy.model import Country
    values = {str(getattr(c, "value", c)).split(",")[0].lower() for c in Country}
    assert job_worker.ALLOWED_COUNTRIES <= values


def test_worker_subprocess_rejects_bad_params_without_touching_the_network():
    with pytest.raises(ScrapeError) as exc:
        subprocess_scrape("indeed", {**{k: v for k, v in OK.items() if k != "site"}, "job_type": "volunteer"}, 30)
    assert exc.value.code == "invalid_params"


def test_worker_timeout_is_enforced():
    with pytest.raises(ScrapeError) as exc:
        subprocess_scrape("indeed", {k: v for k, v in OK.items() if k != "site"}, 0.001)
    assert exc.value.code == "timeout"


@pytest.mark.parametrize("msg,code", [("HTTP 429 Too Many Requests", "blocked_or_throttled"), ("403 Forbidden", "blocked_or_throttled"),
                                      ("captcha required", "blocked_or_throttled"), ("KeyError: 'x'", "scraper_error")])
def test_error_classification(msg, code):
    assert job_worker._classify(msg) == code
