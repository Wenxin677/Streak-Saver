# Deployment (Render)

`render.yaml` is a Blueprint: a **web** service (free) and a **worker** (paid, runs all day), both from the `Dockerfile` (Playwright's image with Chromium, plus uv and the locked dependencies).

## Steps

1. Create a Postgres database (Neon free, or Render Postgres). On Neon, `neon env pull` gives `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct); the project is linked by `neon.ts`.
2. In Render: New, Blueprint, pick this repo and the branch named in `render.yaml` (`claude/focused-hamilton-raz7cr`). Both services have `branch:` set to it, so they deploy from there; after merging, change it to the default branch.
3. In the `streak-saver` environment group set `DATABASE_URL` and `FIELD_ENCRYPTION_KEY` (generate once, see `.env.example`). `SECRET_KEY` is generated.
4. Open the web URL and sign up: the first account is allowed, later ones are closed unless `SIGNUP_OPEN=true`.
5. On your own computer run `manage.py tiktok_login`, then upload `tiktok-session.json` on the TikTok page.
6. Set the auto-reply time on the Auto-reply page and turn it on.

## Env vars

| Name | Meaning |
|---|---|
| `SECRET_KEY` | Django secret (required when `DEBUG` is off) |
| `DATABASE_URL` | Postgres connection string (on Neon, the pooled one) |
| `DATABASE_URL_UNPOOLED` | Neon's direct connection string, used only to run migrations at start |
| `FIELD_ENCRYPTION_KEY` | Fernet key; the same in web and worker; losing it means connecting TikTok again |
| `TIKTOK_ADAPTER` | `playwright` (real) or `fake` |
| `SIGNUP_OPEN` | `true` lets more people sign up (default: first account only) |

## Not verified

The Dockerfile and `render.yaml` were written without a Docker daemon or a Render account, so neither has been built or deployed. Chromium may need more than the starter plan's memory; if the worker restarts, raise the plan. The Playwright image tag (`v1.64.1-noble`) must equal the `playwright` version in `uv.lock`.
