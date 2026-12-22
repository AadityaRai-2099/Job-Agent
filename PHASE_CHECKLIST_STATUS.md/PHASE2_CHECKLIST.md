# Phase 2 - Resume Parsing: Validation & Security Gate

`python -m pytest` -> 143 tests (Phase 1's 78 adapted + 65 new), all passing at hand-off. Gemini is mocked in the suite;
see "Not yet verified" below.

## Pipeline (all in memory; the uploaded PDF and its filename are never written anywhere)
upload -> size/magic-byte check -> PyMuPDF in a separate process (timeout + memory cap; text only) -> redaction ->
**leak check #1** (fail closed, Gemini never called) -> Gemini (schema + grounding rules in the prompt) ->
Pydantic validation (the chosen track's schema only) -> **leak check #2a** (raw model answer) -> grounding filter ->
**leak check #2b** (final JSON) -> stored as a **draft** version -> you `activate` it.

## Controls and the tests that prove them
| Control | Tests |
|---|---|
| Only PDFs, size-capped, page-capped, no encrypted / image-only / malformed files | `test_pdf_extract.py`, `test_upload.py::test_bad_uploads_rejected_without_calling_gemini`, `test_oversize_upload_rejected` |
| PyMuPDF isolated in a subprocess with timeout; link annotations and metadata never read | `test_worker_timeout_is_enforced`, `test_text_extracted_but_links_and_metadata_never_read` |
| Name / email / phone (any format) / all URLs / handles removed, incl. other people's contacts, split names, invisible-char tricks | `test_redaction.py` |
| Legit text survives (ASP.NET, Node.js, Socket.io, year ranges, metrics) | `test_legit_text_survives` |
| Payload sent to Gemini contains zero personal details | `test_nothing_sent_to_gemini_contains_personal_details` |
| If redaction fails, Gemini is never called | `test_leak_check_blocks_gemini_if_redaction_fails` |
| Model output with personal details is rejected | `test_model_output_with_personal_details_is_rejected` |
| Nothing the resume doesn't say survives (invented skills, metrics, jobs, summaries dropped and reported by path) | `test_grounding.py`, `test_ungrounded_content_is_dropped_and_reported` |
| Bad JSON / wrong schema -> bounded retries -> reject, nothing stored | `test_retries_then_succeeds`, `test_gives_up_after_retry_budget`, `test_wrong_track_shape_is_rejected` |
| Filename never stored; original PDF never stored in plaintext (**Phase 5 keeps it encrypted**, see `PHASE5_CHECKLIST.md`); SHA-256 for duplicate detection; identical re-upload is a no-op | `test_original_pdf_and_filename_are_never_stored_in_plaintext`, `test_hash_stored_instead_of_filename...` |
| Gemini errors mapped (502/503) without echoing content or keys | `test_llm_failures_are_mapped_and_do_not_leak` |
| Resume text treated as data (prompt-injection framing) | `test_prompt_injection_text_in_resume_is_just_data` |
| Versions immutable; drafts never active; one confirmed version enforced by the DB; old versions kept, read only on request | `test_versions.py` |
| Single gateway `get_active_version()` is user-scoped | `test_user_isolation`, `test_activating_latest_keeps_old_version...` |
| Phase 1 -> 2 database migration preserves content | `test_migration.py` |
| Upload endpoints require auth + vault; track must match the profile; other users' profiles are 404 | `test_requires_vault_and_llm_config`, `test_track_must_match...`, `test_cannot_add_version_to_someone_elses_profile` |

## Not yet verified (your first manual run)
- **No real Gemini call has been made** (the build sandbox can't reach it). `GeminiClient` is a thin wrapper; only its
  failure mapping was exercised. Set `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`, upload one real resume, and read
  the draft + `parser_meta.dropped_ungrounded`.
- Expect a tuning round: grounding is strict (e.g. "vision-language model" will not match "vision language models"). Drops
  are reported by path so you can see exactly what to loosen. Schemas carry `schema_version` for when fields change.

## Known limits
- Free tier: Google may use prompts to improve products. Contact details are removed first, but your projects and metrics are in the prompt.
- Redaction heuristics: name tokens under 4 chars or common English words (Will, Mark...) are only removed as part of the full name;
  a bare domain like `asha.dev` is removed only if it is in your vault.
- The memory cap on the PDF worker is POSIX-only (the timeout applies everywhere). The upload size check uses the Content-Length header
  plus a read cap; chunked uploads are bounded by the read cap only.
- Scanned (image-only) PDFs are rejected; no OCR.
- Gemini's schema is embedded in the prompt rather than passed as `response_schema` (our strict models may not be accepted by that dialect); Pydantic enforces it either way.
