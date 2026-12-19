# Phase 4 - Matching: Validation & Security Gate

`python -m pytest` -> 319 tests, all passing (updated 2026-12-19). Gemini is mocked in the suite; see "Not yet verified".

## Flow
search run completes (Phase 3) -> the run's jobs start as `match_status = pending` -> the **top 20** (lexical shortlist, then
Gemini) are scored automatically -> the rest wait until you confirm the next batch with `POST /search/runs/{id}/match-next`.

For each job: build one input from the **latest confirmed resume of every active track** (PII-free JSON, flattened into
`resume_<profile>_<n>` facts) -> Gemini returns `fit_score` (0-100) plus up to 8 evidence picks (`fact_id`, exact
`job_requirement`, `direct` | `equivalent`) -> **code verifies** every pick -> stored on the job with full source attribution.

## Settings (constants in `backend/services/job_matcher.py`)
| Name | Value | Meaning |
|---|---|---|
| `MATCH_BATCH_SIZE` | 20 | jobs scored per batch; further batches need an explicit confirm |
| `MATCH_THRESHOLD` | 75 | `fit_score >= 75` promotes the job to `status = 'matched'`; below stays `discovered` |

## Two different "matched" fields (naming wart, kept to avoid a table rebuild)
| Field | Values | Meaning |
|---|---|---|
| `match_status` | `pending` / `matched` / `failed` | **scoring state.** `matched` here only means "scored successfully" (any score) |
| `status` | `discovered` -> `matched` -> ... | **lifecycle.** `matched` = score cleared the 75 threshold; this is what Phase 5 reads |

Filter qualified jobs with `GET /jobs?status=matched`. Batch result / run audit now report `matched` (>= 75), `below_threshold`
(scored, < 75), `failed`, `remaining`, `batch_size`, `threshold`.

## Controls and the tests that prove them
| Control | Tests |
|---|---|
| Only the first 20 pending jobs are scored; the next batch needs an explicit confirm; 409 when nothing is pending | `test_search_matches_only_initial_twenty_then_waits_for_confirmation` |
| Threshold is 75 and inclusive; 74 and None do not qualify | `test_threshold_is_75_and_inclusive` |
| Jobs scoring >= 75 become `status = matched`; lower ones stay `discovered` but keep their score + evidence | `test_search_matches_only_initial_twenty...` |
| Shortlist is bounded to the batch size and prefers jobs the resumes have evidence for | `test_shortlist_is_bounded_and_prefers_jobs_with_resume_evidence` |
| Evidence keeps source profile, version and track; cross-track facts allowed | `test_match_uses_cross_track_fact_with_source_and_schema_header` |
| Same fact on primary and other track must cite the primary track | `test_duplicate_evidence_prefers_primary_track` |
| `job_requirement` must be an exact phrase from the job text; unknown `fact_id` rejected | `test_unsupported_job_requirement_is_rejected` |
| Job descriptions and resume text are sent as data, never instructions (system prompt + JSON schema framing) | prompt in `match_job` |
| A failed/invalid model answer marks only that job `failed` with a rule code, never stores model text | `match_pending_batch` (`MatchError.code`) |
| Job links only to its own track's resume (DB trigger) | `test_database_refuses_cross_track_links` |

## Not yet verified
- **No live Gemini matching call has been made.** Run one search, activate at least one resume, and read a few scored jobs
  (`GET /jobs/{id}` -> `match_evidence`). Check that scores are spread sensibly around 75 and that few jobs fail with
  `ungrounded_job_requirement` (the exact-phrase rule is strict, like Phase 2 grounding).
- **75 is a starting point.** Look at `below_threshold` counts per run; if good jobs sit at 65-74, lower it.
- Cost: one Gemini call per job, 20 per batch, on the free tier (rate limits apply).

## Known limits
- The lexical shortlist can rank a job low that the model would have scored high; the confirm step lets you score the rest.
- A job found while matching is not re-scored automatically if you later activate a different resume version.
- `matched_profile_id` points at the job's own-track resume (or stays empty if that track has no active resume), even
  when the strongest evidence came from another track; the evidence list says which.
