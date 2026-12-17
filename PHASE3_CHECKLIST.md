# Phase 3 - Job Discovery: Validation & Security Gate

`python -m pytest` -> 306 tests (Phases 1-2 kept and adapted), all passing at hand-off. JobSpy is mocked in the suite; the real
subprocess path was exercised offline (it fails cleanly with no network). See "Not yet verified".

## Flow
sign in -> fill a **search profile** (track, role terms, job type, location, work mode, min stipend, sites) -> `POST /search/profiles/{id}/runs`
-> one site at a time, in an isolated worker process, politely paced -> rows into a **pandas DataFrame** -> clean, classify, score,
filter, de-duplicate -> suspicious jobs **discarded and replaced** from the rest of the pool (extra result pages fetched if needed)
-> best-ranked, site-balanced **<= 50** -> parameterized insert into SQLite with the track tag -> audit row (counts only).

## The 0-5 trust score (one point per check passed; higher = safer; percent = score x 20)
| # | Check | Looks for |
|---|---|---|
| 1 | no_fee_request (**hard**: failing = discarded) | registration/training/security-deposit style payment demands, pay-to-apply, gift cards, buy-our-kit. "No registration fee" is correctly ignored |
| 2 | no_pressure_language | apply quickly/now, limited seats, urgent hiring, immediate joining, no interview, guaranteed placement, "easy apply" wording |
| 3 | no_off_platform_contact | WhatsApp/Telegram contact, DM us, free-mail (gmail/yahoo/...) recruiter addresses |
| 4 | company_presence | a real company name (not "Confidential"/"A leading MNC") plus at least one online-presence signal (company URL, rating, industry, size...) |
| 5 | realistic_offer | description >= 150 chars and no "earn 5000/day", guaranteed income, MLM, copy-paste jobs |
Plus a hard discard (not scored) for text that tries to instruct an AI model ("ignore previous instructions"). A job is discarded when a hard
rule fires OR the score is below `MIN_TRUST_SCORE` (default 3). Flags are stored as rule ids only, never the matched text.

## Controls and the tests that prove them
| Control | Tests |
|---|---|
| Total cap: never more than 50 stored per run, balanced across sites; configurable but bounded | `test_total_cap_is_exactly_50_balanced_across_sites`, `test_cap_is_configurable_but_never_exceeded`, `test_round_robin_selection...` |
| Suspicious jobs discarded and **replaced** by later candidates (second page fetched) | `test_suspicious_jobs_are_discarded_and_replaced...`, `test_all_suspicious_stores_nothing` |
| Each flag/check and the 0-5 arithmetic, incl. negation and false-positive guards | `test_trust.py` (46 cases) |
| Jobs stored per track; the same posting under two tracks = two rows; never mixed | `test_jobs_are_stored_per_track_and_never_mixed` |
| Database itself refuses cross-track/owner links (job <-> resume, job <-> search profile; track can't flip) | `test_database_refuses_cross_track_links`, `UNIQUE(user, track, hash)` |
| Stipend / work-mode / job-type filters applied; unknown salary or mode kept and flagged | `test_stipend_and_work_mode_filters...`, `test_job_pipeline.py` |
| Cross-site duplicates keep the richer copy; re-runs don't duplicate | `test_same_job_on_two_sites...`, `test_rerun_does_not_duplicate_known_jobs` |
| One blocked site = `partial`; all blocked = `failed`; crashes contained, no leakage | `test_one_blocked_site...`, `test_all_sites_failing...`, `test_scraper_crash_is_contained` |
| Cooldown (429 + Retry-After) and one run in flight per user (409); stale runs failed on restart | `test_cooldown...`, `test_only_one_run_in_progress...`, `test_stale_running_runs_are_failed_on_startup` |
| Nothing personal sent to job sites | `test_nothing_personal_is_sent_to_job_sites` |
| Stored text is clean: HTML/scripts stripped, recruiter emails/phones removed, 20k cap, http(s)-only URLs | `test_description_is_stripped...`, `test_stored_descriptions_have_no_html...`, `test_invalid_urls_rejected` |
| Audit stores counts and rule ids, no scraped content | `test_run_audit_holds_counts_not_content` |
| Search form validated: site allowlist, <=3 terms, charset limits, country/job-type enums, track must exist | `test_search_api.py` |
| Auth and per-user isolation on every new endpoint | `test_requires_auth`, `test_isolation_between_users`, `test_jobs_listing...` |
| JobSpy worker: strict payload validation, killable on timeout, no app secrets in its environment, our arguments match the pinned library | `test_job_worker.py` |
| v2 -> v3 migration (old jobs table replaced or backed up) | `test_migration.py` |

## Not yet verified (your first live run)
- **No real site has been scraped** (the build sandbox has no access to them). Run `python scripts/try_scrape.py indeed "ml intern" Chennai`
  (also `linkedin`, `naukri`) to see what each site really returns: how many rows, salary/description presence, and the trust scores.
- **Calibrate `company_presence`.** Sites supply different company fields; if one site rarely provides any, that check will fail for its jobs.
  Each run's audit has `check_failures_by_site`, which shows exactly where that happens. A job can fail two soft checks and still pass (score 3).

## User test and merge hand-off
The automated suite passed at hand-off, but live scraping has not been verified. Before merging this phase into `main`:
1. Run `python -m pytest` from the project root.
2. Run one live smoke test, for example `python scripts/try_scrape.py indeed "ml intern" Chennai`, and review the returned fields and trust scores. If useful, repeat for `linkedin` or `naukri`.
3. If the results look acceptable, merge the Phase 3 changes into `main`. Do not treat the offline/mocked tests as proof that a live site currently works.

## Known limits
- JobSpy is unofficial and pinned (1.5.0). Sites change; LinkedIn throttles quickly (a throttled site shows up as `blocked_or_throttled`). Scraping may breach site terms: accepted earlier.
- The trust score is a heuristic filter, not proof of legitimacy; scammers adapt. Your approval step remains the final gate.
- "Easy apply" is matched as wording inside a description, not LinkedIn's own Easy Apply button (a normal platform feature).
- Work mode is a best guess (JobSpy has no hybrid filter); Naukri's "Work from office" label can be a default, so text evidence overrides it.
- Salary -> monthly uses 22 working days and 160 hours; a different currency from your filter isn't compared. Stripping phone-like numbers can also remove a 10-13 digit range inside a description.
- One location and one job type per search profile (make several profiles for more). Dedup is by title + company + city, so reworded copies of one job won't merge.
- Runs execute in background threads of the API process; a restart marks any in-flight run `failed`.
- Job descriptions are untrusted text. They are stored as data and posts that try to instruct an AI are discarded, but Phase 4 must still never treat them as instructions.
