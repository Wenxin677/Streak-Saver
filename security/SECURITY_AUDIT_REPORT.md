# Security audit report

Date: 2026-12-22. Scope: the changes `07274d3..bfd583d` and the application at `bfd583d`.

**Overall: CONDITIONALLY READY. This is not a "secure for deployment" verdict**
(reasons in [PRODUCTION_SECURITY_CHECKLIST.md](PRODUCTION_SECURITY_CHECKLIST.md#final-status)).
No unresolved Critical or High finding was found. That is a statement about what was
examined, not proof that none exists. Nothing was tested against a live or staging site,
and nothing on PostgreSQL.

Related: [REMEDIATION_LOG.md](REMEDIATION_LOG.md) (fixes, commits, rollback),
[SECURITY_TEST_RESULTS.md](SECURITY_TEST_RESULTS.md) (measurements),
[ASSESSMENT_PLAN.md](ASSESSMENT_PLAN.md) (original findings and remediation options),
[THREAT_MODEL.md](THREAT_MODEL.md) (its scenario severities rate attack paths, so they
can be higher than the severity of one finding below),
[DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md).

## Findings

Status: **FIXED** (changed and tested), **PARTIAL** (part of the risk or its verification
remains), **OPEN** (not addressed), **DEFERRED** (needs owner approval, not given),
**ACCEPTED** (kept on purpose, or no defect).

### Medium

| ID | Finding | Component | Status | Evidence / remaining |
|---|---|---|---|---|
| INFRA-1 | Django 6.1.2 had 11 published CVEs | dependencies | FIXED | 6.1.4 in `uv.lock` (`0b3cb7b`); advisories not triaged one by one |
| AUTH-1 | 10 bad passwords for a username block log-in from every new browser for 15 min | `accounts/throttle.py` | OPEN | read from code; a browser with `known_login` is unaffected |
| AUTH-2 | No password change, reset or recovery page | `accounts`, `config/urls.py` | OPEN | manual options in [SECURITY_OPERATIONS.md](SECURITY_OPERATIONS.md#owner-password) |
| AUTH-3 / INFRA-14 | First-account sign-up is open until the owner registers; no sign-up throttle | `accounts/views.py` | OPEN | `GET /signup/` with no users returned 200; production state unverified |
| HELP-1 | Unsigned self-update bundle: a compromised site means code on paired laptops | `laptop/updater.py` | ACCEPTED | ADR-0012 |

### Low

| ID | Finding | Component | Status | Evidence / remaining |
|---|---|---|---|---|
| INFRA-2 | `DJANGO_ALLOW_ASYNC_UNSAFE` set at import (`async.E001`) | `config/settings.py` | FIXED | override removed (`1c9012e`); `check --deploy` clean |
| INFRA-3 | Container runs as root | `Dockerfile` | DEFERRED | no `USER` line |
| INFRA-4 | Heavy base image; unused `cryptography`; `playwright` in production | `Dockerfile`, `pyproject.toml` | DEFERRED | still declared |
| INFRA-5 | CI actions pinned to tags | `.github/workflows/ci.yml` | DEFERRED | unchanged |
| INFRA-6 | No dependency scanning or Dependabot | CI | DEFERRED | unchanged |
| INFRA-11 | Forwarded-proto trust and health check under SSL redirect unverified | settings, `render.yaml` | OPEN | plain HTTP `/login/` returns 301 in the test client; Render behaviour unverified |
| INFRA-16 | Telegram alerts carry contact names | `core/notify.py` | ACCEPTED | opt-in |
| INFRA-17 | Neon role, backups, retention undocumented; `sslmode` not set in settings | hosting | OPEN | unverified, owner action |
| INFRA-18 | `migrate` runs at container start | `Dockerfile` | DEFERRED | unchanged |
| INFRA-20 | Env variants, docs and tooling could enter the image | `.dockerignore` | FIXED | `5c59890`, `8a66e9d`; image not built to confirm; test modules inside apps are still copied |
| AUTH-4 | Throttle counter not atomic | `core/limits.py` | OPEN | planned as a safe fix, not done |
| AUTH-5 | Cache cull at 10,000 entries may drop lock-out counters | `config/settings.py` | OPEN | planned as a safe fix, not done |
| AUTH-6 | 24 h sliding session, no absolute lifetime | settings | DEFERRED | unchanged |
| AUTH-7 | `/admin/` public at the default path, no 2FA | `config/urls.py` | DEFERRED | log-in is throttled |
| AUTH-8 | Send recording had no transaction or lock | `streaks/services.py` | FIXED | `3185bec`; row lock untested (needs PostgreSQL); no database constraint added |
| AUTH-9 | Unbounded chat growth; no request rate limit | `inbox/services.py` | PARTIAL | 5000 visible chats per account (`9a7615c`, `acb085d`); hidden rows not counted; no rate limit |
| FE-1 | CSP lacked `base-uri`, `form-action`, `object-src` | settings | FIXED | `1c9012e` |
| FE-2 | No `Permissions-Policy` or `Cross-Origin-Resource-Policy` | `config/middleware.py` | FIXED | `1c9012e` |
| FE-3 | Stashed profile card written with `innerHTML` unchecked | `assets/js/profile-card.js` | FIXED | `30c4b3a`, `4748976` |
| FE-4 | Saved send run trusted its helper address | `assets/js/send-all.js` | FIXED | `702fcc3`, `daaca5e` |
| FE-5 | Helper token in `localStorage` | `assets/js` | ACCEPTED | by design; depends on no XSS |
| FE-6 | Install command depends on strict `ALLOWED_HOSTS` | `inbox/laptop_install.py` | PARTIAL | bad Host returned 400 in the test client; production value unverified |
| FE-9 | htmx 2.0.11 advisories and script-execution defaults | `assets/js/htmx.min.js` | OPEN | not verified |
| HELP-2 | Local process can claim the token during the 600 s pairing window | `laptop/helper.py` | OPEN | helper not changed |
| HELP-3 | Helper token never rotates | `laptop/helper.py` | DEFERRED | manual rotation in SECURITY_OPERATIONS |
| HELP-4 | Laptop dependencies unpinned | bundle | DEFERRED | unchanged |
| HELP-5 | Install scripts unzip without a name allowlist | `inbox/laptop_install.py` | OPEN | planned as a safe fix, not done |
| HELP-6 | Installer downloads embedding the Host had no `Cache-Control` | `inbox/views.py` | FIXED | `4e3d503` (`never_cache`) |
| HELP-7 | Tracebacks written to `helper.log` | `laptop/helper.py` | OPEN | helper not changed |

### Informational

| ID | Finding | Component | Status | Evidence / remaining |
|---|---|---|---|---|
| AUTH-10 | Stale `exclude = ("session",)` | `inbox/admin.py` | FIXED | `4e3d503` |
| HELP-8 | Threat model overstated download protection | `docs/security/threat-model.md` | FIXED | `bdd7940` |
| HASH | PBKDF2, not Argon2id | settings | DEFERRED | needs a new dependency |
| IDOR | Object access across users | site views | ACCEPTED | no defect; now covered by two-user tests |
| HIST | Secrets in git history | repository | PARTIAL | none found by regex scans; gitleaks not run, unreachable objects not checked |

### Found during the work

| ID | Severity | Finding | Component | Status | Evidence / remaining |
|---|---|---|---|---|---|
| INPUT-1 | Low | Deeply nested JSON caused a 500 | `inbox/views.py` | FIXED | `06d85cb`; tests in `test_security_access.py` |
| INPUT-2 | Low | A lone surrogate in a report caused a 500 | `inbox/views.py` | FIXED | `06d85cb`. An imported chat holding one still refuses the whole import with 400 (older behaviour, not changed) |
| INPUT-3 | Low | A malformed sends report could be half saved | `inbox/views.py` | FIXED | `06d85cb`; the view is one transaction |
| INPUT-4 | Low | NUL characters, which PostgreSQL text cannot hold, passed input checks | `inbox/services.py`, `inbox/views.py` | FIXED | `06d85cb`; PostgreSQL rejection itself not tested |
| AUTH-11 | Low | The lock-out cache key carried the typed username (which may be a mistyped password, or hold a NUL) | `accounts/throttle.py` | FIXED | `bfd583d`; tested, not independently reviewed |
| DEP-1 | Low | pillow 13.0.0, CVE-2026-137940 (crash in `ImageMath`) | laptop dependency group | OPEN | no fixed release; no `ImageMath` use in this repository; third-party use not checked |

Possible, unconfirmed: a PostgreSQL deadlock between the sends transaction and a
concurrent import (judged low).

## 28-item checklist

PASS (met, with the stated evidence), PARTIAL, OPEN, N/A.

| # | Item | Mark | Evidence |
|---|---|---|---|
| 1 | Authentication flows | PARTIAL | access, sign-up and log-out tests; AUTH-1, AUTH-2, AUTH-3 open |
| 2 | Secrets hidden | PASS | read from the environment (`config/settings.py`); only `.env.example` tracked |
| 3 | Database access | PARTIAL | owner-scoped queries, two-user tests; Neon privileges and TLS unverified |
| 4 | HTTPS | PARTIAL | 301 to HTTPS and HSTS in the test client with `DEBUG` off; no live check |
| 5 | Password hashing | PARTIAL | Django default PBKDF2; Argon2id not adopted |
| 6 | Server-side validation | PASS | type, size and character checks; hostile-input tests (SQLite only) |
| 7 | XSS | PASS | auto-escaping tests, CSP, FE-3 fixed; htmx advisories unverified (FE-9) |
| 8 | Security logging and monitoring | PARTIAL | only the lock-out warning is security specific; no alerting on it |
| 9 | Admin routes | PARTIAL | anonymous and non-staff refused (tests); default path, no 2FA |
| 10 | Parameterized queries | PASS | Django ORM; injection strings stored literally (tests) |
| 11 | Secrets in environment variables | PASS | `SECRET_KEY` required when `DEBUG` is off; Render group (`render.yaml`) |
| 12 | Rate limiting | PARTIAL | log-in only |
| 13 | CORS | PASS | the site sends no CORS headers; the helper allows one exact origin (`laptop/helper.py`) |
| 14 | Security headers | PASS | header check in SECURITY_TEST_RESULTS; static files have no CSP |
| 15 | Session cookies | PARTIAL | secure when `DEBUG` is off; no absolute lifetime (AUTH-6) |
| 16 | CSRF | PASS | every POST without a token returns 403 (tests) |
| 17 | Password reset | N/A | no such feature (AUTH-2) |
| 18 | Upload limits | PASS | no file uploads; 2 MB body cap, 1000 chats per import, 5000 visible per account |
| 19 | Payments | N/A | no payment code |
| 20 | Debug off | PARTIAL | off by default (`env_bool("DEBUG", False)`); production value unverified |
| 21 | Vulnerable dependencies | PARTIAL | production set and npm clean; DEP-1 open |
| 22 | Unused packages | OPEN | `cryptography` has no import (INFRA-4) |
| 23 | Exposed files | PARTIAL | `.dockerignore` tightened; bundle holds no database or env file (test); image not built, live site not probed |
| 24 | Git history secrets | PARTIAL | regex scan only (HIST) |
| 25 | Credential revocation | N/A | no leak found, none needed |
| 26 | Independent review | PARTIAL | two read-only reviews; `bfd583d` not reviewed |
| 27 | Protections tested | PARTIAL | automated tests on SQLite; see "Not done" in SECURITY_TEST_RESULTS |
| 28 | Report | PASS | this document and the three related files |
