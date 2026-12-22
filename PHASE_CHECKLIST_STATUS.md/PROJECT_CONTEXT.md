# Job Application Agent - Project Context

## What it does
User uploads base resumes (one per track: AI/ML, Frontend/Web, Full-Stack) and sets job preferences. The agent finds jobs
(JobSpy), stores them in SQLite, scores resume-to-job fit with grounded LLM scoring, runs an ATS keyword pass on the
best-matching track's resume, renders a PDF, and queues it for **human approval** before anything is submitted.

## Locked decisions
- Submission always passes a human approval gate in the UI. No logging into LinkedIn/Indeed; no job-site credentials stored.
- Job discovery: JobSpy scraping (expect rate limits/blocks -> Phase 3 must handle throttling and partial failure).
- Matching: LLM-only structured scoring with strict grounding. Score design deferred.
- Tailoring never rewrites resume content. It canonicalizes keywords the resume already contains (java -> Java) and
  *flags* missing JD keywords for the user. Layout formatting comes later.
- Privacy: name/email/phone/links are entered once at sign-up, stored encrypted in `pii_vault`, stripped from resumes
  before any Gemini call, and merged back only at approval time. Resume JSON in the DB is PII-free by construction.
- Tracks never mix: each track has its own Pydantic schema + PyMuPDF extraction config (`backend/resume_schemas/`).
- Every table carries `user_id`; registration closes after the first user.

## Phases (each must pass its validation + security gate before the next starts)
| # | Phase | Status |
|---|-------|--------|
| 1 | Backend foundation: SQLite schema, auth, PII vault, per-track schemas, resume-profile CRUD | **built, 78 tests passing** |
| 2 | Resume parsing: upload, PyMuPDF extraction per track, redaction, Gemini structured parse, grounding, versioned drafts | **built, 143 tests passing; needs your first live Gemini run** |
| 3 | Job discovery: search profiles per track, JobSpy (LinkedIn/Naukri/Indeed), 0-5 trust score + scam flags, <=50 cap, DataFrame -> SQLite | **built; 306 automated tests passed at hand-off; needs your first live scrape before merging into `main`** |
| 4 | Matching: grounded evidence scoring (Gemini selects resume evidence, code verifies it), 20 jobs per confirmed batch, **75%+ = `matched`** | **built, 319 tests passing; needs your first live Gemini matching run** (see `PHASE4_CHECKLIST.md`) |
| 5 | Plan A, prepare-only: ranked review queue, your decision (approve/reject), your **original** resume back unchanged, posting link, advice-only tips, you mark it applied yourself. **No submit code exists** | **built, 343 tests passing; untested live** (see `PHASE5_CHECKLIST.md`) |
| 6 | Orchestrator / future automation | |
| 7 | React frontend | **started (rudimentary)**: sign-in/register, jobs table, stats, search profiles, start a run. No resume upload, PII form, match confirmation, or approval UI yet |

## Where the code differs from the original plan (see `CHANGES_LOG.md`)
- Matching is **cross-track aware**, not "best resume within the job's track only": the matcher sees the latest confirmed resume of every active track, prefers the job's own track, and may cite another track's fact when it is a materially stronger match. Every cited fact keeps its source profile/version/track. The job is still linked only to its own track's resume (DB triggers).
- Registration/login enforce an 18+ age check (date of birth, DD/MM/YYYY).

## Job types never mix
A search profile belongs to one track (ai_ml, frontend_web, full_stack, cybersecurity). Every job it finds is stored with that `track_tag`;
the same posting found under two tracks is two rows, `UNIQUE(user, track, hash)`, and database triggers refuse any link between a job and a
resume/search profile of a different track or owner.

## Resume versions
Every upload/edit creates an immutable draft version. Exactly one version per profile is `confirmed` (active) and only that one is
read downstream (`database.get_active_version`). Older versions are kept, never read unless you ask for history or restore one.
Filenames are never stored. The uploaded PDF is stored only encrypted (Fernet, the PII key), so the exact file can be handed back after you approve a job; the parsed resume JSON stays PII-free.

## Run
```
pip install -r requirements.txt
python scripts/gen_env.py          # creates .env with a fresh PII_ENCRYPTION_KEY (back it up!)
# then fill GEMINI_API_KEY and GEMINI_MODEL in .env (GEMINI_MODEL is blank on purpose)
uvicorn backend.main:create_app --factory --reload
python scripts/try_scrape.py indeed "ml intern" Chennai   # optional live smoke test of one site
python -m pytest
```
