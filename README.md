# Streak Saver

Keeps your TikTok streaks alive. Connect one TikTok account, see which chats have a streak, and press **Send now**: the inbox is checked and a sticker goes to each chat with a streak. (A daily schedule is built but switched off until an always-on worker is used: `SCHEDULE_ENABLED`.)

Read [docs/INDEX.md](docs/INDEX.md) first. Honest limits: TikTok has no official API for this, so a headless browser acts as you ([ADR-0001](docs/decisions/ADR-0001-tiktok-via-browser.md)); the TikTok page details have **not** been checked against the live site yet.

## Try it locally (no TikTok needed)

```bash
uv sync
cp .env.example .env        # set TIKTOK_ADAPTER=fake to use a pretend TikTok
uv run python manage.py migrate && uv run python manage.py createcachetable
uv run python manage.py runserver
```

## Use it with TikTok

```bash
uv run playwright install chromium
uv run python manage.py tiktok_login      # sign in once in the window; writes tiktok-session.json
```

Upload that file on the site's TikTok page and press Send now on the Streaks page. Optional, with `SCHEDULE_ENABLED=true`: set the time on the Auto-reply page and keep the worker running:

```bash
uv run python manage.py streak_run
```

Deploying to Render: [docs/architecture/components/deployment.md](docs/architecture/components/deployment.md).

## Checks

```bash
uv run python manage.py test
uv run ruff check . && uv run ruff format --check .
```
