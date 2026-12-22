# Phase 5 - Review, decide, hand back your resume (plan A: prepare only)

`python -m pytest` -> 343 tests, all passing (2026-12-21). Not yet run against your real data.

## Principles (your spec)
- The agent **never submits** anything. There is no submit code and no route containing "submit" (tested). `submitted` only means *you* said you applied.
- The agent **never edits your resume**. The file you get back is the exact PDF you uploaded, byte for byte (tested with SHA-256). Tips are text only.
- **Every decision is yours**, by an explicit request. Nothing moves a job to approved/rejected/applied on its own.
- No cross-resume borrowing (e.g. "add leadership from another resume"): dropped. Matching evidence from other tracks is still *shown*, never copied anywhere.
- No redesign / tailoring: dropped.

## Flow
1. Matching (Phase 4) puts jobs scoring >= 75% in your queue (`status = matched`).
2. `GET /applications/queue` ranks them best-first. `GET /applications/{id}` shows the job, match evidence, rank breakdown, links, which resume was used, and the tips.
3. You decide: `POST /applications/{id}/approve` (or `/reject`). `/reopen` undoes either.
4. After approving: `GET /applications/{id}/resume` returns your original PDF; use `apply.posting_url` (and `company_url` if present) to apply yourself.
5. When you have applied: `POST /applications/{id}/applied`.

Status moves: `matched -> approved -> submitted`; `matched|approved -> rejected`; `approved|rejected -> matched`. Anything else is a 409.

## Ranking (order inside the queue; the 75% gate decides who gets in)
| Factor | Points | How |
|---|---|---|
| Match score | 35 | match % of 100 |
| Trust | 15 | trust score / 5 |
| Salary | 15 | meets your minimum 1.0; below = ratio; **not listed = 0.5 (neutral, no penalty)** |
| Experience | 15 | years parsed from the post vs `max_experience_years` (query param, default 1): within = 1.0, one over = 0.4, more = 0.1, not stated = 0.6; "freshers/entry level" = 0 |
| Freshness | 10 | <=3 days 1.0, <=7 0.8, <=14 0.5, <=30 0.2, older 0.05, unknown 0.4 |
| Location | 10 | remote or in your search city 1.0, elsewhere 0.3, no preference 0.6 |
Every item returns its `rank_factors` with a note, so you can see why it sits where it does. Location, work mode and minimum stipend are also hard filters at discovery.

## Your original resume
- Stored in `resume_originals`, **Fernet-encrypted with the PII key**; filename still never stored. This reverses the old "original PDF is never stored" rule, on purpose, because the file contains your contact details and so is kept encrypted, readable only through your login (`Cache-Control: no-store`).
- Returned only for the **currently confirmed** version of the resume the job was matched with, and only after you approve (gate: approved or submitted).
- **Resumes uploaded before this change have no stored original.** Upload the same PDF again (same profile): it is detected as a duplicate, no Gemini call, and the original is attached. Resumes created from JSON (not uploaded) never have one; the API says so (404).
- If you confirm a newer version after a job was matched, the download is that newer version's upload (the response names `version_no`).

## Tips ("help box"): advice only
`tips[]` on the review response, each `{kind, scope, text}`, kinds: **keywords** (the post asks for X, your resume doesn't say it: "add it only if true"), **wording** (your spelling differs from the post's: `nodejs` vs `Node.js`, `ML` vs `Machine Learning`, lowercase `javascript` in sentences), **style** (no summary, long bullets, bullets without numbers, entries without bullets, short skills list), **format** (general ATS layout advice). Deterministic, no AI call. They read the parsed resume JSON, not the PDF, so layout problems in your actual PDF cannot be detected: the format tips are generic.

## Apply links
`apply.posting_url` is the job page on the site we found it on (LinkedIn / Indeed / Naukri), `company_url` when the scraper had one. Only `http(s)` links are ever returned. The company's own careers page is not guaranteed.

## Tests that prove it (`tests/test_applications.py`)
original stored encrypted and returned byte-for-byte; blocked before approval; manual-JSON resume has no original and says so; re-upload attaches it; decision flow + every invalid move; below-threshold jobs cannot be decided; other users get 404/401; **nothing in the whole flow changes any resume row (snapshot before == after)**; **no route contains "submit" and the only POSTs are the four decisions**; web-links-only; ranking order and explanations; experience parsing; tips never mutate the resume.

## Not yet verified / known limits
- Not run on your real data. Do: re-upload your resume (activates the original), run a search + matching, open `GET /applications/queue`, approve one job, download the resume, compare it with your file.
- Experience parsing is pattern-based: "2+ years experience" works; unusual wording is read as "not stated".
- The queue ranks at most 100 jobs per call.
- The tips dialog and queue screens are not in the frontend yet (Phase 7). The API is ready for them.
