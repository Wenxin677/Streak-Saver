# Security assessment plan

> **Status after remediation (2026-12-22):** this is the pre-fix snapshot and is kept as
> written. Current finding status:
> [SECURITY_AUDIT_REPORT.md](SECURITY_AUDIT_REPORT.md); fixes:
> [REMEDIATION_LOG.md](REMEDIATION_LOG.md); verdict: CONDITIONALLY READY
> ([checklist](PRODUCTION_SECURITY_CHECKLIST.md)).

Status: PRELIMINARY. Findings below come from read-only discovery (code reading, `pip-audit`,
`manage.py check --deploy` in a scratch environment, a regex scan of git history). **None
has been reproduced or tested at runtime.** Django could not be run in the discovery
sandbox (it has Python 3.13; the project requires 3.14), except `check --deploy` in a
scratch environment. Architecture: [PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md).

Legend. Status: CONFIRMED (read in code or tool output), POTENTIAL (needs a test or an
environment fact), RECOMMENDATION (hardening, no defect). Category: **A** = safe automatic
fix after tests; **B** = owner approval required first (auth architecture, hashing, schema,
data migration, credential rotation, hosting/deploy secrets, disabling features; and per
`CLAUDE.md`: adding/removing dependencies, changing CI/CD, changing public APIs, deleting
files). Line numbers refer to the audited commit.

## 1. Consolidated discovery findings

Result so far: **no Critical and no High findings.** INFRA-1 severity is provisional until
the 11 advisories are triaged for exploitability.

### Medium

| ID | Finding | Status | Evidence | Remediation |
|---|---|---|---|---|
| INFRA-1 | Django 6.1.2 has 11 known CVEs per `pip-audit`, fixed in 6.1.3 / 6.1.4. Not yet triaged against how this app uses Django | CONFIRMED (tool) | `uv.lock:149-150`, `pyproject.toml` (`django~=6.1`) | **B** dependency bump to latest 6.1.x, then full tests |
| AUTH-1 | Per-username lockout: anyone can send 10 bad passwords for the owner's username and block log-in from every new browser for 15 min (a browser with the signed `known_login` cookie is unaffected) | POTENTIAL | `accounts/throttle.py:55-66, 88-97` | **B** (auth design: add per-IP bucket or backoff) |
| AUTH-2 | No password change, reset or recovery flow; a forgotten password needs admin/shell access | CONFIRMED (design) | `accounts/urls.py` (only `signup/`), `config/urls.py` | **B** |
| AUTH-3 / INFRA-14 | First-account sign-up is open to anyone until the owner registers; on a fresh deploy there is a race window, and sign-up has no throttle | POTENTIAL | `accounts/views.py:23-34`, `config/settings.py:201` | **B** (owner creates account first / admin-created user); observation of the real state needs owner answers (section 4) |
| HELP-1 | Unsigned self-update bundle: a compromised site (or Render/GitHub account) means code execution on every paired laptop. Mitigations exist (allowlisted names, size caps, version check, self-test) but no signature. Accepted in ADR-0012 | CONFIRMED (accepted) | `laptop/updater.py:1-60, 100-140`, `inbox/laptop_install.py:61-81` | **B** (signing = new key management) |

### Low

| ID | Finding | Status | Evidence | Remediation |
|---|---|---|---|---|
| INFRA-2 | `check --deploy` reports `async.E001` because `DJANGO_ALLOW_ASYNC_UNSAFE` is set at import. The comment's rationale (server-side Playwright) is stale since ADR-0010. Removal needs a full-test run to confirm nothing relies on it | CONFIRMED (tool) | `config/settings.py:20-26` | **A** after test verification |
| INFRA-3 | Container runs as root (no `USER`) | CONFIRMED | `Dockerfile` (no `USER`) | **B** (deploy change; verify Render and write paths) |
| INFRA-4 | Heavy Playwright base image, unused `cryptography` dependency (no import in any `.py`), `playwright` in production deps (only tests and the laptop use it) | CONFIRMED | `Dockerfile:4`, `pyproject.toml` deps | **B** (dependency/base-image change) |
| INFRA-5 | CI actions pinned to tags, not commit SHAs | CONFIRMED | `.github/workflows/ci.yml:18-19` | **B** (CI change) |
| INFRA-6 | No dependency scanning or Dependabot configuration | CONFIRMED | `.github/` holds only `workflows/ci.yml` | **B** (CI/config addition) |
| INFRA-11 | `SECURE_PROXY_SSL_HEADER` trusts `X-Forwarded-Proto`; whether the Render health check `/login/` passes under `SECURE_SSL_REDIRECT` and whether the proxy strips client-sent forwarded headers is unverified | POTENTIAL | `config/settings.py:221-228`, `render.yaml` | **A** verify only; fix, if needed, is **B** |
| INFRA-16 | Telegram alerts carry contact display names to a third party. Opt-in (both vars set), accepted | CONFIRMED (accepted) | `core/notify.py`, `streaks/alerts.py:51-60` | none; keep documented |
| INFRA-17 | Neon role privileges, backups, retention not documented; `sslmode` not enforced in settings (relies on the URL) | POTENTIAL / UNVERIFIED | `config/settings.py:133-141` | **B** (owner / hosting) |
| INFRA-18 | `migrate` runs at every container start (a bad migration blocks boot; app and schema change together) | CONFIRMED | `Dockerfile:22` | **B** (deploy change); document as accepted otherwise |
| INFRA-20 | `.dockerignore` lacks `.env.*`, `.claude`, `docs`, `tests`, `node_modules`, so they can enter the image layer (`COPY . .`) | CONFIRMED | `.dockerignore`, `Dockerfile:15` | **A** (edit, no deletion) |
| AUTH-4 | Throttle counter is not atomic (cache read then write); parallel guesses can slip past the limit slightly | CONFIRMED | `core/limits.py:28-37` | **A** |
| AUTH-5 | `DatabaseCache` culls at `MAX_ENTRIES` 10,000; a flood of cache keys could evict lockout counters | POTENTIAL | `config/settings.py:163` | **A** (raise limit / test cull behaviour); dedicated table is **B** (schema) |
| AUTH-6 | Session is sliding 24 h with no absolute lifetime | CONFIRMED | `config/settings.py:207-208` | **B** (auth design) |
| AUTH-7 | `/admin/` at the default path, public, no 2FA (log-in is throttled) | CONFIRMED | `config/urls.py:9` | **B** (path change or 2FA) |
| AUTH-8 | `record_laptop_sends` has no transaction or lock, so two parallel reports can double-count a day's streak. `core.limits.one_at_a_time` is defined but used by no production code (grep), so threat-model T8 "lock per account" is stale; `SendRun` is also unused outside models | CONFIRMED | `streaks/services.py:131-188`, `core/limits.py:13`, `docs/security/threat-model.md` T8 | **A** (`transaction.atomic` + row lock); DB constraint is **B**; fix the doc claim |
| AUTH-9 | Unbounded `Conversation` growth: `/inbox/import/` (1000 chats per call, arbitrary handles) has no throttle; same for `/inbox/sends/` and `/inbox/accounts/add/` (max 5 accounts) | POTENTIAL | `inbox/views.py:100, 232, 314`, `inbox/services.py` `MAX_IMPORT` | **A** (per-account cap / rate limit) |
| FE-1 | CSP lacks `base-uri`, `form-action`, `object-src` | CONFIRMED | `config/settings.py:97-113` | **A** |
| FE-2 | No `Permissions-Policy` or `Cross-Origin-Resource-Policy` headers | CONFIRMED | `config/settings.py` MIDDLEWARE list | **A** |
| FE-3 | `profile-card.js` writes sessionStorage HTML into the DOM with `innerHTML`; the value is a server-rendered same-origin response, so exploiting it needs prior script injection | POTENTIAL | `assets/js/profile-card.js:34-42, 233` | **A** |
| FE-4 | `send-all.js` trusts the saved run's `base` URL from sessionStorage; a tampered value could send the helper token to another base (needs prior XSS) | POTENTIAL | `assets/js/send-all.js:33-40, 502-510` | **A** (accept only the loopback helper origin) |
| FE-5 | Helper bearer token in `localStorage` (by design; readable only via XSS on the site origin) | CONFIRMED (by design) | `assets/js/laptop.js:8`, `send-all.js:9` | none now; depends on FE-1/FE-3/FE-4 and CSP |
| FE-6 | The `curl ... | bash` install command depends on strict `ALLOWED_HOSTS` for the Host-derived address (also regex-validated) | POTENTIAL | `inbox/views.py:416`, `inbox/laptop_install.py:36-39` | **A** verify config with owner; test host-header cases |
| FE-9 | Verify htmx 2.0.11 advisories and that `allowScriptTags` / `allowEval` defaults are not enabling script execution; `htmx-config` only sets indicator styles and history cache | POTENTIAL | `assets/js/htmx.min.js`, `templates/base.html:7` | **A** verify; replacing the vendored file is **B** |
| HELP-2 | While the 600 s pairing window is open (after `install`/`pair`), any local process able to forge `Origin` and `Host` can claim the token. Outside the window the owner gets an Allow dialog | POTENTIAL | `laptop/helper.py:255-275, 392-396, 434-440` | **A** (helper change; bump `HELPER_VERSION`) |
| HELP-3 | Helper token is created once and never rotates or expires | CONFIRMED | `laptop/helper.py:156-171` | **B** (credential lifecycle) |
| HELP-4 | Laptop dependencies are unpinned (`>=`); no lock file ships in the bundle | CONFIRMED | `pyproject.toml` `laptop` group, `inbox/laptop_install.py:61-81` | **B** (dependency / bundle contents) |
| HELP-5 | Install scripts extract with `unzip -o` / `tar -xf` without the updater's file-name allowlist | CONFIRMED | `inbox/laptop_install.py:108, 135-140` | **A** (site-side script change) |
| HELP-6 | Public `bundle.zip` / `install.sh` embed the Host-derived site address with no `Cache-Control` / `Vary` | CONFIRMED | `inbox/views.py:448-466` | **A** |
| HELP-7 | Tracebacks printed to the helper's stdout, which is `helper.log` | CONFIRMED | `laptop/helper.py:725, 852, 966, 1301` | **A** (low) |

### Informational

| ID | Finding | Status | Evidence | Remediation |
|---|---|---|---|---|
| AUTH-10 | Stale `exclude = ("session",)` in the TikTokAccount admin (no such field) | CONFIRMED | `inbox/admin.py:9` | **A** |
| HELP-8 | Threat-model T18/T22 overstate: `bundle.zip` and `install.sh` are public (only the setup download needs a login) | CONFIRMED | `inbox/views.py:446-466`, `docs/security/threat-model.md` | **A** (docs) |
| HASH | Password hasher is the Django default PBKDF2; Argon2id is not used | CONFIRMED | `config/settings.py` (no `PASSWORD_HASHERS`) | **B** (hashing change; needs a new dependency) |
| IDOR | No IDOR found: every `<pk>` view resolves through the owner's accounts (`account.conversations`, `owner_accounts`, `get_object_or_404(..., account=account)`) | CONFIRMED (read) | table in PROJECT_ARCHITECTURE.md section 5; `inbox/services.py:94-123, 539-767`, `streaks/views.py` | runtime tests in section 2 |
| HIST | No real secret found in 169 reachable commits across 4 refs. Regex-based; gitleaks not run; unreachable objects not checked | CONFIRMED (limited) | `git log` scan | optionally run gitleaks (a tool install, ask first) |

## 2. Test plan

Prerequisite: a Python 3.14 environment (`uv sync --frozen`, then `uv run python
manage.py test`). Without it the Django suite cannot run; laptop unit tests that import
Django-free modules may run on older Python (UNVERIFIED). Browser tests need Chromium
(`uv run playwright install chromium`) and skip themselves without it.

| Phase | Checks | Needs 3.14 |
|---|---|---|
| Baseline | `ruff check .`, `ruff format --check .`, `makemigrations --check --dry-run`, full `manage.py test` before any change; record counts | yes |
| Auth | log-in throttle (10 failures, known-device bucket, lock expiry); sign-up open/closed, concurrent first sign-up; session cookie flags, expiry; `/admin/` log-in uses the same throttle; password validators | yes |
| Authz / IDOR | two users, each `<pk>` route (table in architecture doc section 5) with the other user's pks returns 404/ignored; `account` ids in JSON bodies and `?account=`; anonymous access to every route redirects | yes |
| Input | import/sends JSON: oversize, wrong types, bad `partial`, 1000+ chats, long strings, avatar host filter (`clean_avatar`); template autoescaping with hostile names; `set_streaks` odd values | yes |
| API / headers | `curl` against a local run with DEBUG off: CSRF on every POST, CSP, HSTS, cookies flags, X-Frame-Options, GZip + CSRF masking, Host header cases for install script | yes |
| Infra | `check --deploy` (target: clean after INFRA-2), `pip-audit`, Docker build, health check under SSL redirect (Render, owner-assisted) | partly |
| Helper | `laptop/test_*.py` including `test_updater.py`: Origin/Host/token checks, pairing window, bundle validation | UNVERIFIED which run on 3.13 |
| Regression | the Streak Saver flows (import, mark streaks, Send now record, pause, rename merge, multi-account switch) and the 3D companion (`assets/js/streak-pet.js`, dashboard render) must be untouched: no diff in those files and the existing suite stays green | yes |

Every fix gets a test that fails before and passes after; no test is deleted or weakened.

## 3. Proposed remediation order and approvals

Order: (1) baseline tests; (2) Category A items, one small commit each, tests after each:
INFRA-2, FE-1, FE-2, FE-3, FE-4, HELP-5/6/7, AUTH-4, AUTH-8, AUTH-9, AUTH-10, INFRA-20,
HELP-2, doc fixes (HELP-8, threat-model T8); (3) after owner answers, Category B items in
the order INFRA-1, AUTH-3, AUTH-1, then the rest by owner choice. Any helper change needs a
`HELPER_VERSION` bump so paired laptops can update.

### Category B: owner approval required

| ID | Vulnerability | Why unsafe | Proposed fix | Side effects | Rollback | Testing |
|---|---|---|---|---|---|---|
| INFRA-1 | Django 6.1.2 known CVEs | exploitable depending on advisory | bump to latest 6.1.x in `pyproject.toml`/`uv.lock` | possible behaviour changes; Render rebuild | revert the lock commit and redeploy | triage advisories, full suite, `pip-audit` clean |
| AUTH-3 | open first-account sign-up on fresh deploy | a stranger could claim the only account | confirm the owner account exists; else create it first, keep `SIGNUP_OPEN` false; optional throttle | none if account exists | n/a (config) | sign-up closed test, concurrent test |
| AUTH-1 | username lock-out denial of service | owner locked out for 15 min | add per-IP or progressive limits keyed with the known-device bucket | proxy IP trust must be right | revert code | throttle tests |
| AUTH-2 | no password change/recovery | forgotten password = admin shell | add change-password view (Django built-in); recovery stays admin-only | new routes (public API change) | revert | auth tests |
| AUTH-6 | no absolute session lifetime | stolen cookie kept alive by activity | cap session age with a stored start time | users re-log-in daily/weekly | revert | session tests |
| AUTH-7 | default public `/admin/` | brute-force and recon surface | move path via env or add 2FA | bookmarks change; 2FA adds a dependency | revert | admin log-in tests |
| HASH | PBKDF2 hasher | weaker than Argon2id vs GPUs | add Argon2id as first hasher (existing hashes upgrade on log-in) | new dependency | remove from list, hashes still verify | log-in and upgrade tests |
| AUTH-5 / AUTH-8 (constraint) | cache cull; no DB-level send uniqueness | counters or day logic could be bypassed | dedicated lockout table / unique constraint | schema migration, data check | reverse migration | migration + concurrency tests |
| INFRA-3 / 4 / 18 | root container, heavy image, migrate at start | larger blast radius, slow cold start | `USER` non-root; slimmer base; drop unused deps; migrate as a release step | rebuild, Render settings | previous image/commit | Docker build, boot, health check |
| INFRA-5 / 6 | CI tags not SHAs, no scanning | supply-chain drift | pin SHAs; add Dependabot and `pip-audit` job | CI change | revert workflow | CI run |
| INFRA-17 | Neon privileges, backups, `sslmode` | data exposure or loss | owner reviews Neon role, backup retention; add `sslmode=require` to URL | connection failures if wrong | restore previous URL | connect test |
| HELP-1 | unsigned update bundle | site compromise = laptop code execution | sign the bundle (offline key), verify before swap | key management, rollout | keep old helper version | updater tests with bad signature |
| HELP-3 | token never rotates | long-lived credential | rotate on pair / expiry | re-pairing | revert | helper + page tests |
| HELP-4 | unpinned laptop dependencies | upstream change or compromise reaches laptops | ship a lock file | bundle change | revert | install test |
| FE-9 (if needed) | outdated htmx | known advisory | replace vendored file | UI regressions | restore file | browser tests |

## 4. Open questions for the owner

1. Production values of `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SIGNUP_OPEN` (names only needed; do not share secrets).
2. Does a superuser exist, and how would a forgotten password be recovered?
3. Has the owner account already been created in production (closes AUTH-3)?
4. Neon: role used by the app, backups and retention, whether the connection string requires TLS.
5. Is the Django bump (INFRA-1) approved, and is a non-root container / base-image change acceptable?
6. Is Telegram enabled in production (INFRA-16 applies only then)?
7. Which Category B items are approved now, deferred, or accepted as risk?

## 5. Out of scope and guardrails

- No production changes: no deploys, no Render or Neon settings, no production data access.
- No credential rotation (`SECRET_KEY`, DB, Telegram, helper token) without owner approval.
- No visual or 3D companion changes (`assets/js/streak-pet.js`, pet templates and CSS).
- No removal of working features to hide a finding; no deleted or weakened tests.
- No dependencies added or removed, no CI/CD edits, no schema changes, no public API
  changes, no file deletions without approval (Category B).
- Tests run only against local or test databases; no probing of the live site.
