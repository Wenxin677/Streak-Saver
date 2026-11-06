# Streak Saver

Keeps your TikTok streaks alive. A small helper on your laptop opens a browser window where you sign in to TikTok, reads your chats, and (when you press **Send now**) sends the fire emoji to each chat you marked as having a streak. The site stores the chat list and a log of what was sent; it never holds a TikTok login, cookie or password. Optional Telegram alerts tell you about a lost streak or a chat that keeps failing. The site can be installed as an app from the browser.

Read [docs/INDEX.md](docs/INDEX.md) first. Honest limits: TikTok has no official API for this, so a browser window on your laptop acts as you; the TikTok page details have **not** been checked against the live site yet.

## Try it locally

```bash
uv sync
cp .env.example .env
uv run python manage.py migrate && uv run python manage.py createcachetable
uv run python manage.py runserver
```

## Use it with TikTok

Sign in to the site, open **Settings**, and press **Check Nyro**, then the setup button for your computer (once; the same button updates an old Nyro) (it installs Nyro, the laptop helper; `uv` must be installed first). Then press **Connect**: a browser window opens on your laptop. Sign in to TikTok there (only the first time); your chats are read and the site asks which of them have a streak. **Send now** (dashboard or Streaks page) then sends from that same window. See [docs/architecture/components/laptop-bot.md](docs/architecture/components/laptop-bot.md).

Deploying to Render: [docs/architecture/components/deployment.md](docs/architecture/components/deployment.md).

## Checks

```bash
uv run python manage.py test
uv run ruff check . && uv run ruff format --check .
```
