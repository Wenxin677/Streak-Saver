# Architecture Overview: Streak Saver

- Status: accepted (v1)
- Last updated: 2026-10-31

## 1. What it does

1. Connects **one TikTok account** per user.
2. Reads the **chat inbox** and finds the chats with a **streak** (the flame and day count).
3. On **Send now** (or, with `SCHEDULE_ENABLED` and a worker, at a time the user sets), sends **one sticker** to every chat that has a streak, once per day.

## 2. Where it comes from

The structure is copied from the Computer Science A project (Simplified Business): a Django server-rendered monolith, htmx, plain-CSS design system "Clear", `core/` helpers, the same `services.py` / `views.py` split, the same docs rules. Left out on purpose: businesses and tenancy, inventory, publishing, analytics, AI, chat, sales, plans, Tailwind sign-in art, translations, the installable app, and every setting page.

## 3. Shape

```mermaid
flowchart LR
    U[Owner<br/>browser] -- pages, Send now --> W[Web service<br/>Django + gunicorn<br/>1 worker, 4 threads]
    W --> DB[(Postgres)]
    W -- background thread:<br/>headless Chromium,<br/>saved session --> T[TikTok Messages page]
    K[Optional worker<br/>manage.py streak_run] -.-> DB
    K -. same job .-> T
```

The web service shows state and, on **Send now**, runs the job in a background thread inside the request's process (state in `SendRun`, polled by the page). The **worker** is optional: it is the only way to send at a set time, because a free web service sleeps ([ADR-0003](../decisions/ADR-0003-send-now-free-hosting.md), which partly supersedes [ADR-0002](../decisions/ADR-0002-worker-on-render.md)). Both call the same function, `streaks.services.send_today`.

## 4. Stack

| Layer | Choice |
|---|---|
| Language, framework | Python 3.14, Django 6.1 |
| Pages | Server-rendered templates, htmx (vendored), plain CSS `assets/css/app.css` |
| Database | SQLite locally, Postgres on Render |
| TikTok | Playwright (headless Chromium) with a saved, encrypted session ([ADR-0001](../decisions/ADR-0001-tiktok-via-browser.md)) |
| Secrets | Fernet encryption (`core/crypto.py`), key in `FIELD_ENCRYPTION_KEY` |
| Hosting | Render free web service ([ADR-0003](../decisions/ADR-0003-send-now-free-hosting.md)); a paid worker is optional ([ADR-0002](../decisions/ADR-0002-worker-on-render.md)); one Docker image |
| Quality | Ruff, Django test runner |

Approved dependencies: `django`, `psycopg[binary]`, `dj-database-url`, `whitenoise`, `gunicorn`, `cryptography`, `playwright`. Dev: `ruff`. Anything else needs the owner's approval.

## 5. Apps

```
accounts  <--  inbox  <--  streaks
```

| App | Owns |
|---|---|
| `accounts` | `User`, login lock-out (`throttle.py`), sign-up (first account only unless `SIGNUP_OPEN`) |
| `inbox` | `TikTokAccount`, `Conversation`, connectors (`adapters/`), streak reading (`streak.py`), checks |
| `streaks` | `Schedule`, `Send` log, `SendRun`, the daily send rules, Send now (`runs.py`), the `streak_run` command, the home and schedule pages |
| `core` | `crypto.py`, `limits.py` (locks), `deadline.py` |

Only `inbox/adapters/` may talk to TikTok. Only `inbox/adapters/selectors.py` knows how TikTok's page is built.

`config/pwa.py` serves `/manifest.json`, `/sw.js` and `/offline/`: the site can be installed as an app; the service worker stores only static files and the offline page.

## 6. Cross-cutting rules

- Every query is filtered by the signed-in user's own `TikTokAccount`; another user's data never appears.
- Time: `USE_TZ = True`; the schedule has its own IANA time zone and "today" means that zone's day.
- No inline scripts or styles (CSP `self` only).
- Errors from TikTok become `TikTokError` with a user-safe message; details go to logs, never secrets.
