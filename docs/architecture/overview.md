# Architecture Overview: Streak Saver

- Status: accepted (v1)
- Last updated: 2026-11-04

## 1. What it does

1. Keeps a list of the chats of **one TikTok account** per user. The list comes from the **laptop helper**, called **Nyro** in the app: a browser window on the owner's laptop where the owner signs in to TikTok, which reads the chat list.
2. The owner marks the chats that have a **streak** (TikTok's web page shows no flame).
3. On **Send now** the laptop helper sends **one fire emoji** (or a sticker) to every marked chat that has not had one today, from that same window, and the page tells the site what went out.

The site never holds a TikTok login, cookie or password ([ADR-0010](../decisions/ADR-0010-remove-server-side-tiktok.md)).

## 2. Where it comes from

The structure is copied from the Computer Science A project (Simplified Business): a Django server-rendered monolith, htmx, plain-CSS design system "Clear", `core/` helpers, the same `services.py` / `views.py` split, the same docs rules. Left out on purpose: businesses and tenancy, inventory, publishing, analytics, AI, chat, sales, plans, Tailwind sign-in art, translations.

## 3. Shape

```mermaid
flowchart LR
    U[Owner<br/>browser] -- pages --> W[Web service<br/>Django + gunicorn]
    W --> DB[(Postgres)]
    U -- fetch, 127.0.0.1 --> H[Nyro, the laptop helper<br/>laptop/helper.py]
    H -- visible browser window,<br/>owner signed in --> T[TikTok Messages page]
    U -- chat list, send results --> W
```

The web service shows state and stores what the page posts: the chat list (`POST /inbox/import/`) and the send results (`POST /inbox/sends/`). The page talks to the helper on `127.0.0.1` with a paired token ([laptop bot](components/laptop-bot.md)). Nothing runs on a timer and nothing on the server talks to TikTok.

## 4. Stack

| Layer | Choice |
|---|---|
| Language, framework | Python 3.14, Django 6.1 |
| Pages | Server-rendered templates, htmx (vendored), plain CSS `assets/css/app.css` (laptop-first: a bar across the top, then the page). Tab links are plain links that `assets/js/nav.js` takes over: only `#main` is swapped (with a view transition), the newest click wins, Back and Forward and scroll positions are handled there, and the other tabs are preloaded in the background when a page opens, and again on hover, focus, press or touch (`assets/js/preload.js`) |
| Database | SQLite locally, Postgres on Render |
| TikTok | Playwright on the owner's laptop, with its own profile folder holding the login ([ADR-0009](../decisions/ADR-0009-connect-reads-chats-in-laptop-browser.md)) |
| Hosting | Render free web service ([deployment](components/deployment.md)); one Docker image |
| Quality | Ruff, Django test runner |

Approved dependencies: `django`, `psycopg[binary]`, `dj-database-url`, `whitenoise`, `gunicorn`, `cryptography` (now unused), `playwright`. Dev: `ruff`. Laptop group: `pyautogui`, `opencv-python`, `Pillow`, `playwright`. Anything else needs the owner's approval.

## 5. Apps

```
accounts  <--  inbox  <--  streaks
```

| App | Owns |
|---|---|
| `accounts` | `User`, login lock-out (`throttle.py`), sign-up (first account only unless `SIGNUP_OPEN`) |
| `inbox` | `TikTokAccount`, `Conversation`, the chat import and the streak picker, the page names shared with the laptop (`adapters/selectors.py`), the laptop installer |
| `streaks` | `Schedule` (the send settings), the `Send` log, the daily send rules (`pending`, `record_laptop_sends`), the dashboard, Telegram alerts |
| `core` | `limits.py` (locks), `deadline.py`, `notify.py` |

Only the laptop helper talks to TikTok. Only `inbox/adapters/selectors.py` knows how TikTok's page is built (the helper bundle ships it as `tiktok_selectors.py`).

`config/pwa.py` serves `/manifest.json`, `/sw.js` and `/offline/`: the site can be installed as an app; the service worker stores only static files and the offline page.

## 6. Cross-cutting rules

- Every query is filtered by the signed-in user's own `TikTokAccount`; another user's data never appears.
- Time: `USE_TZ = True`; the schedule has its own IANA time zone and "today" means that zone's day.
- No inline scripts or styles (CSP `self` only).
- The site stores no TikTok secret. Errors become `TikTokError` with a user-safe message; details go to logs, never secrets.
