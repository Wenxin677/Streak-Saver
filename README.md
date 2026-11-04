# Streak Saver

Keeps your TikTok streaks alive. Connect one TikTok account, see which chats have a streak, and press **Send now**: the inbox is checked and a sticker goes to each chat with a streak. A daily schedule can run on the free plan through a protected cron endpoint and a GitHub Actions timer (`CRON_SECRET`, `SCHEDULE_ENABLED`), and optional Telegram alerts tell you when TikTok signs you out or a streak is lost. The site can be installed as an app from the browser.

Read [docs/INDEX.md](docs/INDEX.md) first. Honest limits: TikTok has no official API for this, so a headless browser acts as you ([ADR-0001](docs/decisions/ADR-0001-tiktok-via-browser.md)); the TikTok page details have **not** been checked against the live site yet.

## Try it locally (no TikTok needed)

```bash
uv sync
cp .env.example .env        # set TIKTOK_ADAPTER=fake to use a pretend TikTok
uv run python manage.py migrate && uv run python manage.py createcachetable
uv run python manage.py runserver
```

## Use it with TikTok

*(Removed from the Settings page on 2026-11-04; the page now offers only the laptop bot. Kept for reference.)* On the **Settings** page press **Connect TikTok**: sign in at tiktok.com in your browser, copy the `sessionid` cookie value from the developer tools (the page lists the steps for Chrome, Edge, Firefox and Safari) and paste it. Press **Test connection**, then Send now on the Streaks page. This paste method is **not yet tested against the real TikTok**; if it fails, use the fallback, which signs in in a real browser window on your own computer:

```bash
uv run playwright install chromium
uv run python manage.py tiktok_login      # writes tiktok-session.json
```

Upload that file under "Advanced" on the Settings page. Optional, with `SCHEDULE_ENABLED=true`: set the time on the Auto-reply page and keep the worker running:

```bash
uv run python manage.py streak_run
```

Automatic sending on the free plan and alerts: see the env vars and steps in the deployment page.

Deploying to Render: [docs/architecture/components/deployment.md](docs/architecture/components/deployment.md).

## Checks

```bash
uv run python manage.py test
uv run ruff check . && uv run ruff format --check .
```
