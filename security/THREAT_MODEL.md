# Threat model (security audit)

Written 2026-12-22 against commit `8a66e9d`, from reading the code. Nothing here was
tested against the live site, TikTok, Render or Neon. System shape and endpoints:
[PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md). Finding IDs:
[ASSESSMENT_PLAN.md](ASSESSMENT_PLAN.md) (a pre-fix snapshot). Per-feature threats T1 to
T24: [docs/security/threat-model.md](../docs/security/threat-model.md).

## Assets

| Asset | Where |
|---|---|
| TikTok account and its login | laptop Playwright profile folders only (ADR-0010) |
| Contact names, handles, message previews, avatar links, streaks | database; also the browser, and Telegram if alerts are on (names) |
| Owner log-in: password hash, sessions, `known_login` cookie | database, browser |
| Helper bearer token | laptop config folder; browser `localStorage` |
| `SECRET_KEY`, `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, Telegram bot token | Render environment |
| Code and release path | GitHub `main`, Render build, `bundle.zip` |

## Actors and privileges

| Actor | Can do |
|---|---|
| Anonymous visitor | log-in page, sign-up only while open, PWA files, `/static/`, `laptop/bundle.zip`, `laptop/install.sh`, the `/admin/` log-in form |
| Signed-in user (normally the single owner) | read and change only their own accounts, chats, send settings and send log |
| Staff / superuser | Django admin: users, TikTok accounts, chats, schedules and sends of everyone. Whether one exists in production: UNVERIFIED |
| Local process on the laptop, same OS user | read the token file and the TikTok profile; forge `Origin`/`Host` to the helper |
| The site (server and its JavaScript) | trusted root: it can use the helper token in the owner's browser and it supplies the helper's updates |
| Render, Neon | run the code; see traffic, secrets (Render) and all stored data |
| Telegram | receives alert text (opt-in) |
| TikTok | page content the helper reads (untrusted input); can limit or ban the account |
| PyPI, astral.sh, image and action publishers, npm | supply code to the build, CI and laptops |

Threat actors: opportunistic internet attacker or bot; a targeted person who knows the
owner's username; a contact who controls their own TikTok name or messages; a malicious
website open in the owner's browser; local malware or another person at the laptop; a
compromised dependency, provider or repository account.

## Attack surfaces

- Public HTTP routes and log-in forms (`/login/`, `/admin/`, `/signup/`).
- Authenticated POST routes, mainly JSON `/inbox/import/` and `/inbox/sends/`.
- Text from TikTok rendered in pages and admin, and sent to Telegram.
- Browser storage read by page scripts (`localStorage`, `sessionStorage`).
- Helper on `127.0.0.1:18765`, including `/pair` and `/update`.
- Installer scripts and the bundle.
- Build and deploy path: GitHub, Actions, Render, container images, packages.

## Trust boundaries

1. Browser to site: all request data is untrusted.
2. Browser to helper: exact Origin, loopback Host, bearer token.
3. Helper to TikTok: page content is untrusted.
4. Helper to site (updates): no signature; trust in the site and TLS is total (ADR-0012).
5. Site to database and to Telegram.
6. GitHub to Render: a push to `main` deploys.

## Abuse scenarios

Severity is a judgement for a single-owner app, not a scanner score. "-" in the finding
column means no ID was assigned.

| Category and scenario | Existing control | Residual risk | Severity | Finding |
|---|---|---|---|---|
| **Unauthorized access**: stranger registers on a fresh deploy | sign-up only while no user exists or `SIGNUP_OPEN` (`accounts/views.py:23-34`, `config/settings.py:200`) | race before the owner registers; no sign-up throttle; production state UNVERIFIED | Medium | AUTH-3 |
| **Unauthorized access**: anonymous use of app routes | `@login_required` (`inbox/views.py`, `streaks/views.py`) | public: bundle and `install.sh` (source and site address only) | Low | HELP-8 |
| **Account takeover**: password guessing | 10 failures per username lock for 15 min (`accounts/throttle.py:56-101`); 12-character minimum (`config/settings.py:167-172`) | counter not atomic; cache cull at 10,000 rows may drop counters; no second factor, also on `/admin/` | Medium | AUTH-4, AUTH-5, AUTH-7 |
| **Account takeover**: takeover of the Render, GitHub or Neon account | outside the repository | full control, including helper updates; MFA on those accounts UNVERIFIED | High if it happens | HELP-1 |
| **Session theft**: cookie stolen or script injected | secure cookies, HSTS, SSL redirect when not DEBUG (`config/settings.py:220-227`); CSP (`:91-110`); Django's default HttpOnly session cookie; never-cache on signed-in pages (`config/middleware.py:21-31`) | a stolen cookie lives as long as it is used (sliding 24 h, no absolute limit) | Low | AUTH-6 |
| **Session theft**: helper token read by script on the site origin, or a tampered saved run redirects it | CSP `script-src 'self'`; saved run accepted only for the page's own addresses (`assets/js/send-all.js:40-50`); stashed card checked (`assets/js/profile-card.js`, `isCard`) | any XSS on the site can use the `localStorage` token; token never expires | Medium | FE-3, FE-4 (fixed), FE-5, HELP-3 |
| **Session theft**: local process claims the token | token file mode 600 (`laptop/helper.py:156-171`); one-time 600 s pairing window, else an Allow prompt (`:257-275`, `:434-441`) | during the window any local process forging headers can claim it | Medium | HELP-2 |
| **Privilege escalation**: user reaches admin | Django `is_staff` check; `UserAdmin` (`accounts/admin.py`) | no path found by reading; default public `/admin/` | Low | AUTH-7 |
| **Streak manipulation**: forged or repeated send reports | login and CSRF; own handles only; streak grows once per local day in one transaction with row locks (`streaks/services.py:132-185`) | the owner (or script in their session) can report sends that did not happen; the lock does nothing on SQLite; no limit on `Send` rows | Low | AUTH-8 (fixed), AUTH-9 |
| **Streak manipulation**: contact fakes a badge in a name or message | badge read from its own element (`inbox/adapters/selectors.py`; T7) | TikTok page changes; not verified against the live site | Low | - |
| **Modifying another user's data**: foreign `pk`, handle or `account` id | lookups go through the owner's accounts (`inbox/services.py:105-140`, `streaks/views.py:124-128`, `:138-145`) | a foreign `account` id in a JSON body falls back to the active account instead of failing. Application-level isolation only | Low | IDOR |
| **Private data exposure**: chat names in caches, logs, alerts or the image | never-cache; lock-out log omits the username (`accounts/throttle.py:77-81`); Telegram opt-in (`core/notify.py:18-41`); `.dockerignore` | names go to Telegram when on; laptop tracebacks go to `helper.log`; database plaintext to anyone with the URL or provider access | Medium | INFRA-16, HELP-7 |
| **API abuse**: oversized or endless requests | 2 MB cap (`config/middleware.py:8-18`); 1000 chats per import and 5000 visible chats per account (`inbox/services.py:649-713`); 5 accounts (`:152`); CSRF | no request rate limit; hidden rows are not counted in the cap, so stored rows can grow past it | Low | AUTH-9 |
| **Database compromise**: leaked `DATABASE_URL` or provider breach | secret only in Render env (`render.yaml`, `sync: false`); passwords hashed (PBKDF2); no TikTok credential stored | all contact data and sessions exposed; role privileges, backups and TLS setting UNVERIFIED | High if it happens | INFRA-17, HASH |
| **Credential leakage**: secret committed, logged or baked into the image | `.gitignore`, `.dockerignore`; Telegram URL never logged (`core/notify.py`) | regex history scan only, no automated secret scanning | Low | HIST, INFRA-6 |
| **Malicious uploads**: none. No file upload; only the JSON chat import | type, length and avatar-host checks (`inbox/services.py:18-40`, `:653`); auto-escaping | hostile display names remain data to handle with care | Low | - |
| **Payments**: none | no payment code | not applicable | - | - |
| **Denial of service**: lock the owner out | a browser with `known_login` counts separately (`accounts/throttle.py:45-58`) | 10 bad attempts block log-in from any new browser for 15 min | Medium | AUTH-1 |
| **Denial of service**: flood the one small web service | body cap; gunicorn 1 worker, 4 threads, 120 s timeout (`Dockerfile`) | a free-plan instance is easy to saturate; no edge rate limit configured here | Low | - |
| **Supply chain**: malicious or vulnerable package, image, action or installer | `uv.lock` for server and CI; CI `contents: read`; uv installed only after a yes (ADR-0011) | laptop packages unpinned; actions and images pinned to tags; no automated scan. See [DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md) | Medium | HELP-4, INFRA-5, INFRA-6 |
| **Supply chain**: hostile update bundle from a compromised site | token, Origin and Host; same-origin redirects, size and name checks, self-test (`laptop/updater.py:32-35, 83-86, 106-`) | unsigned: code runs on the laptop. `/update` needs only the token, so "the owner presses the button" holds only while the site's JavaScript is honest | High if it happens | HELP-1 |
| **Supply chain**: installer unpacks a hostile zip | scripts fetch only from the site address, checked by regex (`inbox/laptop_install.py:34-47`) | `unzip -o` / `tar -xf` without the updater's name allowlist | Low | HELP-5 |

## Accepted risks

Unsigned updates (ADR-0012), contact names to Telegram when enabled, TikTok acting against
automation (ADR-0001), and a same-user program on the laptop. Details in
[docs/security/threat-model.md](../docs/security/threat-model.md).
