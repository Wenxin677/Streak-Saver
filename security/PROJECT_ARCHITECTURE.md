# Project architecture (security view)

> **Status after remediation (2026-12-22):** updated to commit `bfd583d` for the facts
> the fixes changed. Finding status:
> [SECURITY_AUDIT_REPORT.md](SECURITY_AUDIT_REPORT.md).

Snapshot of how Nyro / Streak Saver is built, written for the pre-launch security
audit. Every fact was read from the code; anything not
verifiable from the repository is marked UNVERIFIED. No secret values appear here
(environment variables are listed by name and purpose only).

Related living docs: `docs/architecture/overview.md`, `docs/security/threat-model.md`,
`docs/decisions/` (ADR-0010 no server-side TikTok, ADR-0012 helper self-update).

## 1. Technology stack

| Layer | Technology | Version / source |
|---|---|---|
| Language | Python | `requires-python >=3.14`, `.python-version` = 3.14 (`pyproject.toml`) |
| Web framework | Django (server-rendered monolith, WSGI) | 6.1.4 (`uv.lock`; `pyproject.toml` pins `~=6.1`) |
| App server | gunicorn, 1 worker x 4 threads, timeout 120 s | 26.2.0 (`Dockerfile` CMD) |
| Static files | whitenoise (`CompressedManifestStaticFilesStorage` when not DEBUG) | 6.12.0 |
| DB driver / config | psycopg (binary), dj-database-url | 3.3.6 / 3.1.2 |
| Database | PostgreSQL on Neon (production); SQLite `db.sqlite3` locally | Postgres version UNVERIFIED |
| Cache / locks | Django `DatabaseCache`, table `cache_entries`, `MAX_ENTRIES` 10,000 (`config/settings.py:162`) | - |
| Sessions | Django DB sessions (default engine), 24 h sliding | `SESSION_COOKIE_AGE`, `SESSION_SAVE_EVERY_REQUEST` (`settings.py:206-207`) |
| Front end | Django templates, plain JS in `assets/js/`, vendored htmx | htmx 2.0.11 (`assets/js/htmx.min.js`); `streak-pet.js` is the 3D companion |
| Unused-looking deps | `cryptography` (no import found in any `.py`), `playwright` (used by tests and the laptop helper only) | 50.0.2 / 1.64.1 |
| Container | `mcr.microsoft.com/playwright/python:v1.64.1-noble` base, `uv` 0.11.32 copied from `ghcr.io/astral-sh/uv` | `Dockerfile`; no `USER` line, so root |
| Hosting | Render free web service built from the Dockerfile, deploys branch `main` | `render.yaml` |
| CI | GitHub Actions: ruff check/format, `makemigrations --check`, Playwright Chromium, `manage.py test` | `.github/workflows/ci.yml` (actions pinned to tags `@v4`, `@v6`) |
| Lint | ruff with rule sets E, F, I, B, DJ, S | `pyproject.toml` |
| Alerts | Telegram Bot API, opt-in | `core/notify.py`, `streaks/alerts.py` |
| Laptop helper | Python stdlib HTTP server + Playwright, pyautogui, opencv-python, pillow (`laptop` dependency group, unpinned `>=`; no lock shipped) | `laptop/helper.py`, `HELPER_VERSION = 36` |

Django apps (`INSTALLED_APPS`): `accounts`, `inbox`, `streaks` plus contrib admin/auth/
contenttypes/sessions/messages/staticfiles. `core/` is a plain helper package (not an
installed app): `core/limits.py`, `core/notify.py`, `core/deadline.py`.

## 2. Application architecture

The site never talks to TikTok. It stores chat metadata and shows state. All TikTok
work (reading the chat list, sending the daily message) runs in the **laptop helper**,
which the owner's browser drives over `http://127.0.0.1:18765` (ADR-0010, ADR-0005).

```mermaid
flowchart LR
  subgraph Browser["Owner's browser (site pages + JS)"]
    UI["Django-rendered pages, htmx, assets/js"]
    LS[("localStorage: laptopHelperToken")]
  end
  subgraph Render["Render web service (Docker, gunicorn)"]
    DJ["Django: accounts, inbox, streaks"]
    WN["whitenoise static"]
  end
  DB[("Neon Postgres: users, sessions, chats, sends, cache_entries")]
  subgraph Laptop["Owner's laptop"]
    H["helper.py 127.0.0.1:18765"]
    PW["Playwright + TikTok profile folder"]
    CFG[("config dir: helper-token (600), tiktok-profile* (700)")]
  end
  TT["TikTok web"]
  TG["Telegram Bot API"]
  GH["GitHub (repo, Actions CI)"]
  AS["astral.sh (uv installer)"]

  UI -- "HTTPS, session cookie + CSRF" --> DJ
  DJ --- WN
  DJ -- "TLS (sslmode not enforced in settings)" --> DB
  UI -- "fetch, Bearer token, CORS to loopback" --> H
  LS -.-> UI
  H --> PW --> TT
  H --- CFG
  H -- "GET /inbox/laptop/bundle.zip (self-update, unsigned)" --> DJ
  DJ -- "opt-in alerts (contact names)" --> TG
  GH -- "push to main triggers deploy" --> Render
  H -. "optional uv install, after owner says yes" .-> AS
```

Request path: browser -> Render TLS proxy -> gunicorn -> Django middleware
(`browser_feature_limits`, SecurityMiddleware, GZip, `request_size_limit` 2 MB, whitenoise, Session, Common, CSRF,
Auth, `private_pages` never-cache, Messages, X-Frame-Options, CSP) -> view -> ORM.

Data flow of a streak day: the Settings page asks the helper to read the chat list ->
page POSTs the list as JSON to `/inbox/import/` -> owner marks streaks -> "Send now"
asks the helper to send to the listed handles -> page POSTs the result to
`/inbox/sends/` -> site logs `Send` rows and bumps `streak_days`.

Security-relevant settings (`config/settings.py`): CSP `default-src/script-src/style-src
'self'`, `connect-src 'self' http://127.0.0.1:<port>`, `img-src 'self' data:
https://*.tiktokcdn{,-us,-eu}.com`, `frame-ancestors 'none'`, `base-uri 'self'`,
`form-action 'self'`, `object-src 'none'`. Every response, static files included, also
gets `Permissions-Policy` (camera, microphone, geolocation, payment, usb off) and
`Cross-Origin-Resource-Policy: same-origin` (`config/middleware.py`,
`browser_feature_limits`). When `DEBUG` is off: `SECURE_SSL_REDIRECT`, secure session/CSRF cookies,
HSTS 31536000 s with `includeSubDomains` (no preload), `SECURE_PROXY_SSL_HEADER =
X-Forwarded-Proto`. `SECRET_KEY` is required when DEBUG is off. `security.W021`
(HSTS preload) is silenced. Django's async-safety guard is on (the earlier
`DJANGO_ALLOW_ASYNC_UNSAFE` override was removed).

## 3. Authentication flow

- Custom user `accounts.User` (plain `AbstractUser`). Password hasher: Django default
  (PBKDF2-SHA256; `PASSWORD_HASHERS` not overridden). Validators: user-attribute
  similarity, min length 12, common password, numeric-only.
- Sign-up `/signup/`: open only while no user exists, or when `SIGNUP_OPEN` is true
  (`accounts/views.py:23-34`). Closed returns 404. No throttle on sign-up.
- Log-in `/login/` (`accounts.views.LoginView`) and `/admin/login/` both call
  `authenticate()`, which uses `accounts.throttle.ThrottledModelBackend`: 10 failures per
  normalized username in 15 minutes lock that username (the cache key holds a keyed
  hash of it, not the typed text); a browser holding the signed
  `known_login` cookie (90 days, HttpOnly, SameSite Lax, secure when not DEBUG) is counted
  in a separate bucket. Counters live in the DB cache; the increment is read-then-write
  (`core/limits.py:28-37`).
- Session: DB-backed `sessionid`, 24 h, refreshed on every request (no absolute lifetime).
  Log-out is `django.contrib.auth.views.LogoutView` at `/logout/`.
- No password change, reset or recovery flow exists. Recovery is via Django admin or
  shell by a superuser (whether one exists: UNVERIFIED).
- Authorization model: no roles besides Django's `is_staff`/`is_superuser` for `/admin/`.
  Every site view is `@login_required` and works on the session-selected
  `TikTokAccount` owned by `request.user` (`inbox/services.py:94-123`).

## 4. Database architecture

Relations (all cascade-delete downward):
`User` 1-N `TikTokAccount` (max 5, `services.MAX_ACCOUNTS`) -> 1-N `Conversation`
-> 1-N `Send`; `TikTokAccount` 1-1 `Schedule`; `TikTokAccount` 1-N `SendRun`
(model exists, not used by production code; only models/migrations/tests reference it).
`Conversation.rename_of` is a self-FK (`SET_NULL`). Uniqueness: `(account, handle)` on
`Conversation`; one running `SendRun` per account.

| Table (model) | Sensitive columns | Notes |
|---|---|---|
| `accounts_user` | `password` (PBKDF2 hash), `username`, `email` | Django auth |
| `django_session` | session data | DB sessions |
| `inbox_tiktokaccount` | `label` (TikTok @name), `profile` (laptop folder key, not a secret), `last_error` | no TikTok credential stored (ADR-0010) |
| `inbox_conversation` | **`name`, `handle`, `preview`, `avatar_url`, `tiktok_id`, `renamed_from`, `last_message_at`**: contact names and message previews are the personal data in the system | scoped by `account` FK |
| `streaks_send` | `error` (fixed text) | per chat per day |
| `streaks_schedule` | `timezone`, `text` (emoji) | |
| `cache_entries` | login failure counters, alert dedupe keys, locks | culled over 10,000 rows |

Isolation is application-level only (every query filters by the owner's accounts); there
is no Postgres row-level security. A send report is recorded in one transaction with
the chat rows locked (`streaks/services.py`; the lock is a no-op on SQLite). An account
can hold at most 5000 visible chats (`inbox/services.py`, `MAX_CHATS_PER_ACCOUNT`). Migrations run at every container start over
`DATABASE_URL_UNPOOLED` (`Dockerfile` CMD). Neon role privileges, backup and retention
settings: UNVERIFIED (not in the repository).

## 5. Endpoint table (site)

All state-changing routes are POST and covered by Django CSRF middleware (no
`csrf_exempt` anywhere in non-test code); the page JS sends `X-CSRFToken`. Anonymous
requests to `@login_required` routes get a redirect to `/login/`. "Scoped" means the
object is looked up through the signed-in owner's account(s), so another user's pk gives
404/ignored (exercised by `core/tests/test_security_access.py`, on SQLite).

| URL | Methods | Auth | Object scoping / notes |
|---|---|---|---|
| `/admin/` | GET, POST | staff session | Django admin, default path, throttled log-in, no 2FA |
| `/manifest.json`, `/sw.js`, `/offline/` | GET | public | static PWA content (`config/pwa.py`) |
| `/login/` | GET, POST | public | throttled; CSRF |
| `/logout/` | POST | session | Django `LogoutView` (GET returns 405) |
| `/signup/` | GET, POST | public, 404 when closed | first account only unless `SIGNUP_OPEN` |
| `/` | GET | login | dashboard for the selected account |
| `/inbox/` | GET | login | `?tab=all\|other`; selected account's chats |
| `/inbox/tiktok/` | GET | login | Settings/Connect page; builds helper command from `request.get_host()` |
| `/inbox/accounts/add/` | POST | login | creates account for `request.user`, max 5 |
| `/inbox/accounts/<pk>/switch/` | POST | login | pk must be in the user's accounts, else 404 |
| `/inbox/accounts/<pk>/remove/` | POST | login | same; deletes chats and sends; last account refused |
| `/inbox/laptop/setup/<system>/` | GET | login | `mac` or `windows` installer download, else 404; never cached (also the next two rows) |
| `/inbox/laptop/bundle.zip` | GET | **public** | helper source zip (`laptop_install.bundle_zip`), unsigned |
| `/inbox/laptop/install.sh` | GET | **public** | Mac script with Host-derived site address, validated by regex |
| `/inbox/profile/` | GET | login | selected account numbers (htmx card) |
| `/inbox/edit/` | GET, POST | login | GET redirects; POST `set_streaks` on `account.conversations` only |
| `/inbox/remove/<pk>/` | POST | login | `account.conversations.filter(pk=...)`; refuses chats with a streak |
| `/inbox/streak/<pk>/` | POST | login | scoped to selected account |
| `/inbox/rename/<pk>/merge/`, `/dismiss/` | POST | login | scoped |
| `/inbox/change/<pk>/dismiss/`, `/inbox/notfound/<pk>/dismiss/` | POST | login | scoped |
| `/inbox/import/` | POST | login | JSON chat list, 2 MB cap, max 1000 chats and 5000 visible per account; NUL characters are dropped; `account` id in body must be the owner's, else falls back to active account |
| `/inbox/read-plan/` | GET | login | `?account=` must be the owner's, else active account |
| `/inbox/sends/` | POST | login | JSON handle lists, 2 MB cap; NUL or surrogates refused; one transaction; only handles of the owner's account are logged |
| `/streaks/send-settings/` | POST | login | form on the selected account's `Schedule` |
| `/streaks/send-list/<pk>/` | GET | login | pk must be in the user's accounts, else 404 |
| `/streaks/chats/<pk>/pause/` | POST | login | `get_object_or_404(Conversation, pk, account=account)` |
| `/static/...` | GET | public | whitenoise |

There is no public JSON API, no file upload endpoint (only the JSON chat-list import), no
payment flow, no webhook receiver, no password reset or change endpoint.

## 6. Laptop helper endpoints (`laptop/helper.py`, 127.0.0.1:18765)

Bound to `127.0.0.1` only (`HOST`, line 68). Every request must have `Host` equal to
`127.0.0.1:<port>` or `localhost:<port>` and `Origin` exactly equal to the `--site` the
helper was installed with (`_host_ok`, `_origin_ok`), else 403. CORS replies allow only
that origin, plus `Access-Control-Allow-Private-Network`. Bearer token compared with
`hmac.compare_digest` for everything except `/pair`.

| Endpoint | Method | Auth | Purpose / limits |
|---|---|---|---|
| `/pair` | GET | Origin+Host only; token handed out once during a 600 s window opened by `install`/`pair`, otherwise an Allow/Don't allow dialog on the laptop (60 s wait, 20 s cooldown) | returns the bearer token |
| `/status` | GET | Bearer | version, state |
| `/result` | GET | Bearer | last send result |
| `/run` | POST | Bearer | send to listed handles, body max 32 KB (mouse/keyboard automation via streak_bot) |
| `/scan` | GET, POST | Bearer | read chat list in a Playwright window; POST body max 128 KB |
| `/stop` | POST | Bearer | stop a run |
| `/quit` | POST | Bearer | shut the helper down |
| `/update` | POST | Bearer | self-update from `<site>/inbox/laptop/bundle.zip` (see section 8) |
| `/warm`, `/warm/close` | POST | Bearer | keep/close the hidden browser window, body max 1 KB |
| any other path | - | Bearer | 404; known path with wrong method 405 |

## 7. External services

| Service | Use | Data crossing |
|---|---|---|
| Render | hosts the web service from the Dockerfile; terminates TLS | all site traffic |
| Neon | managed Postgres, pooled address for the app, direct address for migrations | all stored data |
| Telegram Bot API | opt-in alerts (chat failing, streak lost); `core/notify.py` posts to `api.telegram.org` | contact display names and day counts; bot token is in the URL, never logged |
| TikTok | driven only by the laptop helper (Playwright browser window); avatar images loaded by the browser from TikTok CDN hosts allowed in CSP | TikTok login stays on the laptop |
| GitHub | source, Actions CI (`contents: read`); Render deploys `main` | code |
| astral.sh | `uv` installer fetched by the installer scripts only after the owner answers yes (`inbox/laptop_install.py` `UV_SH`/`UV_PS1`) | none from the site |

## 8. Sensitive data locations

| Item | Where | Protection |
|---|---|---|
| Helper bearer token | browser `localStorage` key `laptopHelperToken` (`assets/js/laptop.js`, `send-all.js`); laptop `<config>/streak-saver/helper-token` | file mode 600, folder 700 (`helper.py:156-171`); localStorage readable by any script on the site origin |
| TikTok login | laptop `<config>/streak-saver/tiktok-profile[-key]` (Playwright profile) | mode 700 (`laptop/scan.py:828-829`); never uploaded; never stored by the site |
| `SECRET_KEY`, `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Render environment group `streak-saver` only (`render.yaml`) | `sync: false` / generated; values not in the repo (history scan: see ASSESSMENT_PLAN) |
| Contact names, previews, handles | Postgres `inbox_conversation`; Telegram messages (opt-in); browser DOM | app-level scoping only |
| `sessionid`, `csrftoken`, `known_login` cookies | browser | secure cookies when not DEBUG; `known_login` HttpOnly, signed |
| Helper log | laptop `<config>/streak-saver/helper.log` (macOS LaunchAgent) | tracebacks may be printed (`helper.py:725`); stdout stated not to hold names (`helper.py:1001`) |

## 9. Deployment architecture

Push to `main` -> Render builds the Dockerfile (`uv sync --frozen --no-dev`,
`collectstatic` with a build-only key) -> container start runs
`migrate` and `createcachetable` over the direct Neon URL, then
`gunicorn config.wsgi --workers 1 --threads 4 --timeout 120` on `$PORT`. Health check
path `/login/` (`render.yaml`); whether it passes under `SECURE_SSL_REDIRECT` is
UNVERIFIED. Environment variables (names/purpose only): `SECRET_KEY` (required when not
DEBUG), `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `RENDER_EXTERNAL_HOSTNAME`
(supplied by Render, appended to allowed hosts and trusted origins), `DATABASE_URL`,
`DATABASE_URL_UNPOOLED`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `SIGNUP_OPEN`,
`LAPTOP_HELPER_PORT`, `PORT`. CI also sets `TIKTOK_ADAPTER=fake` (use in code
UNVERIFIED). `.dockerignore` excludes the virtualenv, git data, env files and variants,
SQLite files, `staticfiles`, `tiktok-session*.json`, `node_modules`, tooling folders,
caches, snapshots, `security` and `docs` (image not built to confirm). Production values of `DEBUG`,
`ALLOWED_HOSTS` and `SIGNUP_OPEN` are UNVERIFIED (owner question).

## 10. Trust boundaries

1. **Browser <-> site**: HTTPS, session cookie + CSRF, CSP, HSTS. Untrusted: all request
   data. Controls: `@login_required`, owner-scoped queries, size caps.
2. **Browser <-> helper**: loopback HTTP from the site's page. Trust established by
   exact Origin + loopback Host + bearer token; token fetched via `/pair`. Any script
   running on the site origin (XSS) could use the token.
3. **Helper <-> TikTok**: helper-driven browser with the owner's persistent login;
   TikTok page content is untrusted input (names, previews, avatar URLs). Site-side
   `clean_avatar` limits avatar hosts.
4. **Helper <-> site (updates)**: helper downloads `bundle.zip` over the site's address
   and executes it after a name/size/version/self-test check. No signature; trust in the
   site (and TLS) is total (ADR-0012).
5. **Site <-> DB**: Postgres over the network (TLS enforcement in settings: none
   configured, relies on the Neon URL); pooled connection for the app.
6. **Site <-> Telegram**: outbound HTTPS, token in URL, opt-in.
7. **CI / GitHub**: Actions with read-only `contents`; no deploy secrets in the workflow
   (Render deploys from the repo itself). Third-party actions pinned to tags, not SHAs.
