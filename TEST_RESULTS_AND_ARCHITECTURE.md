# Job Application Agent — Test Results and Architecture

**Report date:** 2026-12-17  
**Validation status:** Automated suite passed; Gemini connectivity smoke test passed.

## Executive summary

The application’s automated test suite completed successfully: **313 passed, 0 failed**. A separate live request to the configured Gemini model returned the expected JSON response. The application settings loader also accepted the configured PII encryption key.

The automated tests use temporary SQLite databases, generated test encryption keys, fake language-model responses, and controlled scraper fixtures. They validate application behavior without putting real resume details into the live Gemini smoke test or making live job-site searches.

| Check | Result |
|---|---|
| Complete automated suite (`python -m pytest -q`) | **313 passed** |
| Gemini API smoke test | **Passed** — response parsed as JSON with the expected `status: "ok"` |
| Configured PII key | Loaded and validated as a Fernet key |
| Live job-site scraping | Not performed |
| Real-resume end-to-end parse through Gemini | Not performed |
| Worktree after validation | No application-code changes |

One non-failing warning came from PyMuPDF: it uses `typing.ByteString`, which is deprecated and slated for removal in Python 3.17.

## How validation was run

The tests ran under the workspace’s Python 3.15 interpreter. The environment initially lacked two project-declared packages; `pandas` and the pinned `python-jobspy==1.5.0` were installed into that interpreter, then the full suite was rerun. No dependency manifest was changed.

```powershell
python -m pytest -q
```

The Gemini smoke test loaded the application settings from `.env`, instantiated the configured Gemini client, sent a generic connectivity prompt (no resume or user PII), and verified that the response was valid JSON with the requested field. The model name used was `gemini-3.5-flash-lite`. Neither key value is included in this report.

## What the automated tests cover

Test fixtures in `tests/conftest.py` create isolated settings and temporary storage for each test. The app is exercised through FastAPI’s `TestClient`; the fixture’s fake LLM records requests and returns deterministic test responses. This makes the suite repeatable and avoids depending on Gemini availability or behavior.

| Area | Coverage |
|---|---|
| Authentication and configuration | Registration and age checks, password/session handling, login throttling, cookies, origin/CORS controls, required and invalid settings |
| Security primitives | Argon2 password hashing, hashed session tokens, Fernet encryption/decryption, wrong-key behavior, rate limiting |
| PII vault | Authenticated read/write, ciphertext at rest, wrong-key failure, one-row update behavior, input validation, rejection of unexpected fields |
| Resume schemas and versions | Per-track schemas, field/size restrictions, user isolation, immutable draft/confirmed versions, activation/restoration, database migration |
| PDF upload and parsing | PDF type/size/page and malformed-file checks, extraction worker timeout, redaction, bounded model retries, error handling |
| Privacy and grounding | PII is removed before model calls; leakage blocks processing; model output is checked for PII; unsupported/invented content is dropped |
| Job pipeline and trust checks | Input cleanup, contact removal, work mode/pay/job-type filters, de-duplication, trust scores, scam flags, prompt-injection rejection |
| Search API and run orchestration | Search-profile validation, cooldown and in-flight protections, caps, replacement of rejected candidates, partial/failure cases, audits, user/track isolation |
| Scraper worker | Parameter validation, pinned JobSpy API compatibility, country values, timeout, and error mapping |

The PII vault tests in [`tests/test_pii_vault.py`](tests/test_pii_vault.py) specifically verify that saved PII can be read back through the API, stored database values are ciphertext, a different key cannot decrypt them, updates do not create extra rows, and invalid input is rejected.

## Architecture overview

The current backend is a Python/FastAPI application backed by SQLite. Routes coordinate request validation and authorization; service modules perform PDF parsing, Gemini calls, redaction/grounding, scraping, job cleanup, and trust scoring. Dependencies such as the LLM and scraper can be injected, allowing tests to replace external services with deterministic fakes.

```mermaid
flowchart TD
    U[User / API client] --> API[FastAPI app and routers]
    API --> AUTH[Session authentication and request controls]
    AUTH --> DB[(SQLite)]
    API --> VAULT[PII vault]
    VAULT -->|Fernet ciphertext| DB
    API --> UPLOAD[Resume upload flow]
    UPLOAD --> PDF[Isolated PDF text worker]
    PDF --> REDACT[Redaction and PII leak checks]
    REDACT --> GEMINI[Gemini JSON generation]
    GEMINI --> GROUND[Track schema, PII checks, grounding]
    GROUND -->|PII-free draft version| DB
    API --> SEARCH[Search profile and run flow]
    SEARCH --> SCRAPER[Isolated JobSpy worker]
    SCRAPER --> PIPE[Clean, filter, score, de-duplicate]
    PIPE --> DB
    PIPE --> AUDIT[Counts and rule-ID audit]
    AUDIT --> DB
```

### Main components

- **Configuration — `backend/config.py`:** Reads `.env`, requires a syntactically valid `PII_ENCRYPTION_KEY`, and loads database, storage, upload, Gemini, and scraping settings. The Gemini client is enabled only when both `GEMINI_API_KEY` and `GEMINI_MODEL` are configured. Secret fields are excluded from settings representations.
- **Application and routes — `backend/main.py`, `backend/routers/`:** Builds the FastAPI app, initializes storage/database state, wires dependencies, applies CORS and request-origin checks, adds security/cache headers, and registers auth, profile, resume, search, and job endpoints.
- **Authentication and authorization — `backend/security.py`, `backend/deps.py`, `backend/routers/auth.py`:** Passwords are Argon2-hashed. Session cookies are HttpOnly and SameSite Strict; only a hash of the session token is stored. Protected endpoints resolve the session to a user and enforce the adult-age check. Login failures are rate-limited.
- **Persistence — `backend/database.py`:** SQLite schema and parameterized CRUD helpers hold users, hashed sessions, encrypted PII, resume profiles and versions, search profiles/runs, and jobs. Schema migrations are applied at startup. Database constraints and triggers help enforce ownership and track boundaries.
- **Schemas — `backend/schemas.py`, `backend/resume_schemas/`:** Pydantic request/response models reject extra fields and validate input. Resume content uses a separate strict schema for each of four tracks: AI/ML, Frontend/Web, Full-Stack, and Cybersecurity.
- **External-service boundaries — `backend/services/gemini.py`, `backend/services/job_scraper.py`:** Gemini and JobSpy are wrapped behind small interfaces. Worker subprocesses receive a restricted environment so application secrets are not passed through to the worker.
- **Tests — `tests/`:** Exercise routes and service logic locally with generated keys, temporary databases, sample PDFs/job rows, fake LLMs, and fake scrapers.

## Data flows

### 1. Startup and authentication

1. Settings are loaded from `.env` and validated. The PII key must be a valid Fernet key; allowed origins cannot be a wildcard.
2. The app initializes the SQLite schema, creates required storage directories, constructs the field cipher and rate limiter, and creates a Gemini client only if both Gemini settings exist.
3. Registration validates input, password length, and age. Passwords are stored as Argon2 hashes.
4. Login creates a random session token for an HttpOnly cookie. The raw token is returned only in the cookie; SQLite stores its SHA-256 hash and expiry. Protected routes look up the hash and scope database access to the authenticated user.

### 2. PII vault

1. The authenticated client submits contact/profile details to `PUT /profile/pii`.
2. Pydantic validates fields such as email, phone, and LinkedIn/GitHub URL domains.
3. The route encrypts each value with Fernet before writing it to `pii_vault`; the table stores ciphertext, not plaintext.
4. `GET /profile/pii` decrypts the saved row for that same authenticated user. A wrong or corrupted key fails decryption rather than returning plaintext.

The automated vault tests use generated per-test keys and disposable databases. In this validation run, loading real application settings also validated the configured key’s Fernet format; the persistent application database was not used for test data.

### 3. Resume upload and parsing

1. An authenticated user must have saved PII and select one registered resume track. Uploads are size-limited and checked for PDF magic bytes; the original filename is not used as stored data.
2. PDF text extraction runs in a separate worker process with page and time limits. The uploaded PDF is passed through memory/standard input; the parser does not save the original PDF to disk.
3. The text is normalized and redacted. A PII leak check runs before any Gemini request; if personal details survive redaction, processing stops.
4. The redacted text and track-specific instructions are sent to Gemini for JSON output. Invalid JSON or schema output is retried within a configured bound.
5. Candidate output is checked for PII, validated against that track’s schema, and grounded against the source text. Unsupported details are removed; the final result is checked for PII again.
6. Only the validated, PII-free profile is saved as a draft version. A SHA-256 digest supports duplicate-upload detection; the filename is never stored. Since Phase 5 the uploaded PDF is kept only as a Fernet-encrypted blob (`resume_originals`) so it can be returned unchanged after you approve a job. The user must explicitly activate/confirm a version before it becomes the active profile.

### 4. Job search and storage

1. The authenticated user saves a validated search profile associated with a resume track.
2. Starting a run snapshots its parameters and enforces a per-user in-flight-run guard and cooldown. Runs can execute in a background thread; tests can configure inline execution for determinism.
3. The runner invokes the scraper site-by-site with bounded result counts, delays, and paging rounds. Scraping runs in a subprocess with only the environment values it needs, not application secrets.
4. Scraped rows are treated as untrusted data. The pipeline cleans text/HTML, removes recruiter contact details, classifies work mode, normalizes salary, applies profile filters, calculates trust checks, rejects suspicious or low-trust results, and de-duplicates jobs.
5. Eligible results are ranked and selected round-robin across sites, subject to the configured cap (default 50). Jobs are stored with their track, owner, search profile, and run identifiers.
6. A run records status, per-site counts/errors, aggregate counts, and rule identifiers for audit. The audit is designed to avoid storing scraped content as audit details. Jobs are then available through authenticated, user-scoped listing/detail APIs.

The trust score is a heuristic signal, not proof that a posting is legitimate. Hard indicators such as fee requests and prompt-injection-like content cause rejection; other checks contribute to a 0–5 score.

## Interpreting the result

The passing suite gives evidence that the tested application logic, validation, privacy guards, and failure handling work under controlled inputs. The separate Gemini smoke test confirms that the configured credentials/model can make a small generation request and return parseable JSON.

These checks do **not** establish that a real resume will parse correctly end-to-end, that live job sites will return usable data, or that the trust heuristic will identify every fraudulent listing. A real resume upload and a live site search were not part of this run. Job-site availability, throttling, and scraping behavior should be checked separately, and any generated resume content or job recommendations should be reviewed by a person.

## Relevant project files

- [Application entry point](backend/main.py)
- [Configuration](backend/config.py)
- [Database schema and helpers](backend/database.py)
- [Authentication and security helpers](backend/security.py)
- [Resume upload/parsing](backend/services/resume_parser.py)
- [Gemini client](backend/services/gemini.py)
- [Job search orchestration](backend/services/search_runner.py)
- [Job processing pipeline](backend/services/job_pipeline.py)
- [Trust checks](backend/services/trust.py)
- [Test fixtures](tests/conftest.py)
- [PII vault tests](tests/test_pii_vault.py)
