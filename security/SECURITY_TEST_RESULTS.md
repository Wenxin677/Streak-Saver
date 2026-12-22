# Security test results

Date: 2026-12-22. Environment: Python 3.14.6, SQLite, `manage.py test --parallel 4`.
Results were measured by the maintainer during the work.

## Test suite

| Run | Result |
|---|---|
| Baseline before changes | `ruff check` and format clean, no migration changes, 1125 tests OK |
| Full run after changes | 1149 OK |
| Full run after changes | 1153 OK |
| Full run after changes | **crashed, no summary** (see below) |
| Final full run, final tree | **1202 tests OK** |

### The crashed run

`inbox.tests.test_preload_tabs` failed: SQLite raised "bad parameter or other API
misuse" in the live-server thread, which logged the user out, and the browser step timed
out. The module then passed 5 of 5 runs alone, the two earlier full runs had no such
error, and the final full run passed. Treated as an intermittent test-infrastructure
flake (shared in-memory SQLite across threads). **The cause is not proven.**

## Deploy check and dependencies

| Check | Result |
|---|---|
| `check --deploy`, `DEBUG` off, before | error `async.E001` |
| `check --deploy`, `DEBUG` off, after | no issues (1 silenced: `security.W021`, HSTS preload) |
| `pip-audit`, `npm audit` | see [DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md) |

## Headers and requests

`DEBUG` off, after `collectstatic`, through Django's test client. **Not a live server.**

| Request | Result |
|---|---|
| Plain HTTP `/login/` | 301 to HTTPS |
| HTTPS `/login/` | CSP with `base-uri 'self'`, `form-action 'self'`, `object-src 'none'`, `frame-ancestors 'none'`; HSTS `max-age=31536000; includeSubDomains`; `nosniff`; Referrer-Policy `same-origin`; COOP and CORP `same-origin`; Permissions-Policy with camera, microphone, geolocation, payment, usb all empty; `X-Frame-Options: DENY`; `no-store`, as on signed-in pages |
| Hashed CSS file | 200; CORP and Permissions-Policy present; `max-age=315360000, immutable`; no CSP (served by WhiteNoise) |
| Bad `Host` | 400 |
| Unknown address | 404, no traceback |
| POST `/login/` without a CSRF token | 403 |
| GET `/logout/` | 405 |
| GET `/signup/` with no users | 200 (the AUTH-3 window) |

## Access, CSRF and hostile input

`core/tests/test_security_access.py` lists every route outside the admin with its access
rule (`ROUTES`) and fails if a route is added without one.

| Area | Verified by the tests |
|---|---|
| Public by design | manifest, service worker, offline, log-in, log-out, sign-up, `laptop/bundle.zip`, `laptop/install.sh` |
| Anonymous | every other route redirects to log-in (or 405) and changes nothing; JSON bodies naming an account are refused |
| Two users | another user's pk gives 404, or a no-op redirect for rename merge/dismiss; foreign `account` ids and handles do not touch the other user's rows |
| CSRF | no view is exempt; every POST without a token is 403, including admin log-in, log-out and delete |
| Admin | anonymous and non-staff users are sent to the admin log-in |
| XSS and injection | hostile names, previews and labels render escaped; injection strings are stored literally |
| Malformed input | wrong types, broken or over-deep JSON, huge ids and lone surrogates: no 500 |

No IDOR or CSRF hole was found. Three real defects were found (INPUT-1 to INPUT-3:
nested JSON 500, lone surrogate 500, half-saved sends report), then fixed and covered.
NUL handling and the log-in cache key were fixed afterwards.

## Independent review (read-only)

| Review | Scope | Verdict | Follow-up |
|---|---|---|---|
| First | all fixes | approve with minor fixes | applied |
| Second | input fix and tests | approve with minor fixes | log-in NUL and a stale comment applied |

Not applied: a lone surrogate in an imported chat still refuses the whole import with 400
(behaviour older than this work); a possible low-risk PostgreSQL deadlock between the
sends transaction and a concurrent import (unconfirmed). The final commit `bfd583d` was
tested but not independently reviewed.

## Not done

- No live or staging testing.
- No Docker build.
- No PostgreSQL: row locks and NUL/surrogate rejection there are untested.
- No real-browser visual check of the 3D companion. `git diff --name-only 07274d3..bfd583d`
  shows no change under templates, CSS, `assets/js/streak-pet.js` or `laptop/`; the only
  front-end scripts changed are `profile-card.js` and `send-all.js`.
- No gitleaks-style scanner.
- No load or performance measurement.
