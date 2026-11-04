# Deployment (Render)

`render.yaml` is a Blueprint with one **web** service on the free plan, from the `Dockerfile` (Playwright's image with Chromium, plus uv and the locked dependencies). There is no worker: sending is the **Send now** button ([ADR-0003](../../decisions/ADR-0003-send-now-free-hosting.md)). gunicorn runs `--workers 1 --threads 4` to save memory; Send now's job runs in a thread of that process.

## Steps

1. Create a Postgres database (Neon free, or Render Postgres). On Neon, `neon env pull` gives `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct); the project is linked by `neon.ts`.
2. In Render: New, Blueprint, pick this repo and its default branch (`main`, as set by `branch:` in `render.yaml`). The service deploys from there.
3. In the `streak-saver` environment group set `DATABASE_URL` and `FIELD_ENCRYPTION_KEY` (generate once, see `.env.example`). `SECRET_KEY` is generated.
4. Open the web URL and sign up: the first account is allowed, later ones are closed unless `SIGNUP_OPEN=true`.
5. (No longer on the Settings page since 2026-11-04; the page now offers only the laptop bot, see the change note. Kept for reference.) Connect TikTok on the Settings page: sign in at tiktok.com in your browser, copy the `sessionid` cookie value (developer tools, Application or Storage, Cookies) and paste it there, then press **Test connection**. If checks or sends fail with "signed you out", or TikTok doesn't accept the pasted cookie, run `manage.py tiktok_login` on your own computer and upload `tiktok-session.json` under "Advanced" on the same page ([ADR-0004](../../decisions/ADR-0004-paste-cookie-connect.md)).
6. On the Streaks page press **Send now** (the free service sleeps when idle; the first load after a sleep is slow).

## Bringing the worker back (optional)

Uncomment the worker block in `render.yaml` (a paid instance, about 7 USD a month, may need more memory for Chromium) and set `SCHEDULE_ENABLED=true` in the env group. The Auto-reply page then works as before.

## Env vars

| Name | Meaning |
|---|---|
| `SECRET_KEY` | Django secret (required when `DEBUG` is off) |
| `DATABASE_URL` | Postgres connection string (on Neon, the pooled one) |
| `DATABASE_URL_UNPOOLED` | Neon's direct connection string, used only to run migrations at start |
| `FIELD_ENCRYPTION_KEY` | Fernet key (the same in web and worker, if one exists); losing it means connecting TikTok again |
| `TIKTOK_ADAPTER` | `playwright` (real) or `fake` |
| `SCHEDULE_ENABLED` | `true` turns on the Auto-reply schedule (needs the worker); default false |
| `SIGNUP_OPEN` | `true` lets more people sign up (default: first account only) |
| `CRON_SECRET` | 32+ character secret for `POST /streaks/cron/run/`; unset turns the endpoint off (404). Needs `SCHEDULE_ENABLED=true` to send |
| `TELEGRAM_BOT_TOKEN` | Optional bot token from @BotFather (secret); with `TELEGRAM_CHAT_ID` turns alerts on |
| `TELEGRAM_CHAT_ID` | Optional chat that receives the alerts |

## Automatic sending on the free plan

Instead of the paid worker, a timer calls the cron endpoint ([change](../../changes/2026/2026-10-31-cron-endpoint.md)):

1. Generate a secret: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. In the Render env group set `CRON_SECRET` to it and `SCHEDULE_ENABLED=true`, then set the time on the Auto-reply page.
3. In GitHub, Settings, Secrets and variables, Actions: add `STREAK_SAVER_URL` (the site's address, no trailing slash) and `CRON_SECRET`. `.github/workflows/streak-cron.yml` then calls the endpoint every 30 minutes (GitHub runs schedules only from the default branch and may delay them). For tighter timing, point cron-job.org at the same endpoint with the same header.

Each call wakes the free service; `run_all` sends only after the set time and once per chat per day.

## Not verified

The Dockerfile and `render.yaml` were written without a Docker daemon or a Render account, so neither has been built or deployed. Chromium's memory use on the free plan's 512 MB was not measured; Send now may be killed for lack of memory (the run then shows as failed after 10 minutes). Chromium is launched with `--disable-dev-shm-usage --disable-gpu` (`LOW_MEMORY_ARGS` in `browser.py`); these are well-known safe flags but untested on Render. `--single-process` and `--no-sandbox` are not used. A Send now run lives in the web process: a redeploy or restart mid-run kills it. The Playwright image tag (`v1.64.1-noble`) must equal the `playwright` version in `uv.lock`.
