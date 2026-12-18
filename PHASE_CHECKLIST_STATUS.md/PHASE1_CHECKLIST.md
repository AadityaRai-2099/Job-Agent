> Superseded in part by Phase 2: manual JSON creation now makes a *draft* version, and resume content lives in `resume_profile_versions`. See PHASE2_CHECKLIST.md.

# Phase 1 - Validation & Security Gate

Run `python -m pytest` - 78 tests, all passing at hand-off. Sign-off = you accept the controls and the known limits below.

## Controls and the tests that prove them
| Control | Tests |
|---|---|
| Secrets fail loudly; no wildcard CORS; secrets absent from repr | `test_config.py` |
| argon2id passwords, never plaintext; min length 12 | `test_security.py`, `test_auth.py::test_password_never_stored_plaintext`, `test_weak_password_rejected` |
| Cookie is HttpOnly + SameSite=Strict; sessions stored only as SHA-256, revoked server-side on logout, expire | `test_register_sets_hardened_cookie`, `test_logout_revokes_server_side`, `test_expired_session_rejected` |
| Login lockout (429 + Retry-After), no user enumeration | `test_login_lockout_even_with_correct_password`, `test_login_errors_do_not_reveal...` |
| Single-user registration closes atomically | `test_registration_closes_after_first_user` |
| CSRF/CORS: foreign origins refused | `test_foreign_origin_blocked_on_state_change`, `test_cors_not_granted_to_foreign_origin` |
| Every endpoint requires auth | `test_unauthenticated_access_denied` |
| PII encrypted at rest (Fernet), wrong key fails closed | `test_pii_vault.py` |
| Resume JSON cannot contain contact fields (schema `extra=forbid`) | `test_contact_fields_impossible_in_every_track` |
| Tracks never mix | `test_tracks_never_mix`, `test_wrong_track_payload_rejected`, immutable `track_tag` |
| Resume JSON containing the user's own PII is rejected (fail closed; also blocked if no vault yet) | `test_pii_in_resume_json_rejected_fail_closed`, `test_requires_vault_first`, `test_pii_guard.py` |
| Per-user isolation on every query | `test_user_isolation` |
| SQL injection inert; FK/cascade/CHECK/UNIQUE integrity | `test_sql_injection_payloads_are_inert`, `test_foreign_keys_and_cascades` |
| Client cannot set `source_pdf_path` (no path traversal surface) | `test_source_pdf_path_cannot_be_client_supplied` |
| API docs off by default; security headers set | `test_docs_disabled_by_default`, `test_health_and_security_headers` |

## Known limits (accepted or deferred)
- **Login limiter is in-memory**: resets on restart, and the per-username counter means someone could lock you out for 15 min.
- **Fernet key lives in `.env`**: anyone with `.env` + the DB can decrypt the vault; losing the key makes the vault unrecoverable. No key rotation yet.
- **`pii_guard` is best-effort**: it catches your exact stored values and format variants (phone spacing, URL forms), not paraphrases. It is the last-line check; real redaction is built and tested in Phase 2.
- **Password policy is length-only** (no breach list).
- **`COOKIE_SECURE` defaults to false** for local http; set true if served over HTTPS.
- **No upload size/type limits yet** - arrive with uploads in Phase 2.
- The `jobs` table exists (so FKs are enforced) but has no endpoints until Phase 3.
