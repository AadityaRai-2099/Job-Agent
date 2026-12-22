# Changes log (work done outside the phase builds)

Backfilled 2026-12-19 from the git history, because several of these were made by other agents/sessions and were not written down.

| Date | Commit | Change |
|---|---|---|
| 2026-12-17 | `f458600` | **Age verification.** `users.date_of_birth` (DD/MM/YYYY in, ISO stored). Registration refuses under 18; login asks for a DOB once for older accounts without one; protected routes enforce adult status. Schema v3 -> v4 migration. |
| 2026-12-17 | `f111ce9` | `TEST_RESULTS_AND_ARCHITECTURE.md`: 313 tests passing, Gemini connectivity smoke test passed, architecture + data-flow write-up. |
| 2026-12-17 | `ca85ba9` | **Phase 4 matching (first cut)** + cross-resume validation: `services/job_matcher.py`, `POST /search/runs/{id}/match-next`, `match_status/match_error/match_evidence_json` on jobs (schema v4 -> v5), `list_latest_active_resume_versions`, tests. |
| 2026-12-18 | `7c525de`, `08598d7` | **React frontend (rudimentary).** Vite + TypeScript + Tailwind + TanStack Query/Table + shadcn-style UI. Does: register/login/logout, jobs table, per-track stats, search profiles (list/create), start a run. Does not yet: resume upload, PII form, match confirmation, approval. API types generated from FastAPI's OpenAPI (`npm run generate:api`). Backend got `response_model`s + `TrackOut`, `SiteOut`, `JobStatsOut`. Phase docs moved into `PHASE_CHECKLIST_STATUS.md/`. |
| 2026-12-19 | (this change) | Phase 4 finished: batch size 8 -> **20**, new **75% threshold** (`status = 'matched'`), `below_threshold` counter, 4 stale matcher tests fixed (test helper lacked `version_no`), integration test rewritten for 20/75, `PHASE4_CHECKLIST.md`, frontend API types regenerated. |
| 2026-12-21 | (this change) | **Phase 5 (plan A) built.** Resumes are never redesigned or automatically submitted. New: `resume_originals` table (your upload kept encrypted; schema v6), `services/job_ranker.py`, `services/resume_tips.py`, `services/keyword_lexicon.py`, `routers/applications.py` (`/applications/queue`, `/{id}`, `/{id}/resume`, approve/reject/applied/reopen), 24 new tests (343 total), frontend API types regenerated. First live scrape confirmed: LinkedIn, 9 jobs, 4.4/5 average trust, 0 with salary. **Resumes uploaded before this change have no stored original: upload the same PDF again to attach it.** |

## Open housekeeping
- `frontend/node_modules/` and `frontend/dist/` are committed (about 9,700 files). Add them to `.gitignore` and `git rm -r --cached` them.
- `PHASE_CHECKLIST_STATUS.md` is a folder, not a file.
- Verified live: job scrape (LinkedIn). Still unverified live: real-resume Gemini parse, Gemini matching run, the Phase 5 flow.
