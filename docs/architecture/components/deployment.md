# Deployment (Render)

`render.yaml` is a Blueprint with one **web** service on the free plan, from the `Dockerfile` (uv and the locked dependencies). There is no worker and no timer: the site only shows state and stores what the laptop helper posts ([ADR-0010](../../decisions/ADR-0010-remove-server-side-tiktok.md)). gunicorn runs `--workers 1 --threads 4` to save memory.

## Steps

1. Create a Postgres database (Neon free, or Render Postgres). On Neon, `neon env pull` gives `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct); the project is linked by `neon.ts`.
2. In Render: New, Blueprint, pick this repo and its default branch (`main`, as set by `branch:` in `render.yaml`). The service deploys from there.
3. In the `streak-saver` environment group set `DATABASE_URL`. `SECRET_KEY` is generated.
4. Open the web URL and sign up: the first account is allowed, later ones are closed unless `SIGNUP_OPEN=true`.
5. On the Settings page open **Download Nyro**, press **Check Nyro**, then the Mac / Windows setup button it shows (the first time), then **Connect**: sign in to TikTok in the browser window that opens on your laptop ([laptop bot](laptop-bot.md)). Nothing about TikTok is entered on the site.
6. On the dashboard or Streaks page press **Send now** (the free service sleeps when idle; the first load after a sleep is slow).

Upgrading from a version that stored a TikTok session: migration `inbox/0005` drops the saved session, so it is deleted from the database. `FIELD_ENCRYPTION_KEY`, `TIKTOK_ADAPTER`, `SCHEDULE_ENABLED` and `CRON_SECRET` can be removed from the env group, and the `STREAK_SAVER_URL` / `CRON_SECRET` GitHub secrets are no longer used.

## Env vars

| Name | Meaning |
|---|---|
| `SECRET_KEY` | Django secret (required when `DEBUG` is off) |
| `DATABASE_URL` | Postgres connection string (on Neon, the pooled one) |
| `DATABASE_URL_UNPOOLED` | Neon's direct connection string, used only to run migrations at start |
| `SIGNUP_OPEN` | `true` lets more people sign up (default: first account only) |
| `LAPTOP_HELPER_PORT` | Port of the laptop helper (default 18765); the CSP `connect-src` follows it |
| `TELEGRAM_BOT_TOKEN` | Optional bot token from @BotFather (secret); with `TELEGRAM_CHAT_ID` turns alerts on |
| `TELEGRAM_CHAT_ID` | Optional chat that receives the alerts |

## Not verified

The Dockerfile and `render.yaml` were written without a Docker daemon or a Render account, so neither has been built or deployed. The Dockerfile still uses the Playwright base image although the server no longer runs a browser (backlog). The Playwright image tag (`v1.64.1-noble`) must equal the `playwright` version in `uv.lock`.
