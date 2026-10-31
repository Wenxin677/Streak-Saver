# Telegram alerts when something needs the owner
- Date: 2026-10-31
- Type: feat
- Related: backlog "Email or push alert when the session expires"
## Problem
When TikTok signs the session out, a chat keeps failing, or a streak is lost, nobody is told until they open the site.
## Approach (and alternatives rejected)
- Channel: a Telegram bot the owner creates (free). Settings `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`; if either is empty, alerts are off and nothing is called.
- `core/notify.py`: `is_configured()` and `send(text) -> bool`. Standard library `urllib.request` POST to `https://api.telegram.org/bot<token>/sendMessage` with `chat_id`, `text`, `disable_web_page_preview=true`, timeout 10 s. The URL, token and response body are never logged; on any exception only the exception class name is logged (warning) and `False` is returned. No new dependency.
- `streaks/alerts.py`: Django signal receivers, connected in `StreaksConfig.ready()`, so no service code changed. Each alert is sent from `transaction.on_commit`, so a save never waits on the network and nothing is sent for a rolled-back change.
- One alert per account, kind and key per UTC day, using `cache.add(...)` with a 26 h expiry (the key for the error text is the first 16 hex characters of its SHA-256).
- Triggers:
  1. `TikTokAccount` saved with `update_fields` containing `last_error`, non-empty: "Streak Saver: <last_error>".
  2. `Conversation` streak goes from above 0 to 0 on a single-row save (`pre_save` reads the old value with one query): "Streak lost with <name> (was N days)." A bulk `.update()` (used elsewhere to zero chats missing from a check) sends no signal; this is intended, a missing chat is not a confirmed loss.
  3. A new failed `Send` brings that chat's failures for that `day` to `MAX_TRIES`: "Couldn't send to <name> <MAX_TRIES> times today. The streak may end."
- Rejected: email (needs SMTP setup), a Telegram client library (new dependency), calling notify from the services (touches more code).
- Cache note: the dedupe lives in the shared database cache (`cache_entries`), so it holds across processes and restarts; a cache cull (over 10,000 entries) could at worst repeat an alert.
## Setup
1. In Telegram, message @BotFather, send `/newbot`, follow the prompts, copy the bot token.
2. Open a chat with your new bot and send it any message.
3. Get your chat id: open `https://api.telegram.org/bot<token>/getUpdates` in a browser and read `message.chat.id`.
4. On Render, set the environment variables `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, then redeploy.
## Privacy
Contact display names leave the server to Telegram (in the streak-lost and failed-send messages). The bot token is a secret: set it only as an environment variable.
## Files touched
`core/notify.py`, `streaks/alerts.py`, `streaks/apps.py`, `config/settings.py`, `streaks/tests/test_alerts.py`, this doc.
## Verification (commands run + results)
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: 119 tests pass (no network calls; settings are empty in tests).
- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- `DEBUG=true uv run python manage.py makemigrations --check --dry-run`: no changes.
- Not verified: a real message to Telegram (no bot token available here).
## Follow-ups
None.
## Docs to update after merge
- `.env.example`, `README.md`, `docs/architecture/components/deployment.md`, `render.yaml`: new optional env vars `TELEGRAM_BOT_TOKEN` (bot token from @BotFather, secret) and `TELEGRAM_CHAT_ID` (chat that receives alerts). Either empty means alerts are off. In `render.yaml` the token should be `sync: false`.
- `docs/security/threat-model.md`: new rows. (a) Contact display names are sent to Telegram when alerts are on; mitigation: opt-in, only names in streak alerts, accepted risk. (b) The bot token is a secret that appears in the request URL; mitigation: env only, never logged, the exception class name is the only thing logged on failure.
- `docs/architecture/overview.md` and `docs/architecture/components/streaks.md`: alerts are signal receivers in `streaks/alerts.py`, sent on commit, deduplicated once per UTC day via the cache; the sender is `core/notify.py`.
- `docs/backlog.md`: close "Email or push alert when the session expires".
- `docs/INDEX.md`: link this change.
