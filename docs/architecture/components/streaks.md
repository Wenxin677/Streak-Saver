# Streaks (schedule and daily send)

Built 2026-10-30; Send now added 2026-10-31. Code: `streaks/`.

## Data

- `Schedule` (one per account): `enabled`, `send_time` and `timezone` (the owner's), `kind` (sticker or emoji; **emoji by default since 2026-11-04**, the fire emoji), `text` (the emoji), `emoji_fallback`, `last_done_day`.
- `SendRun`: one press of Send now: `status` (running, done, failed), `started_at`, `finished_at`, a user-safe `summary`. A partial unique constraint allows one running row per account. The thread beats in the cache (`send-run-beat:<run id>`) at the start and before each pause; a run is reported failed when read after 10 minutes without a beat, or after 30 minutes in all (when the per-account lock expires).
- `Send`: one try for one chat on one local day: `sent`, `sent_emoji` or `failed`, a safe error text, the streak length at the time.

- `Conversation.send_paused` (inbox): a chat the owner paused with the Pause button on the Streaks page; the daily send skips it, and a check keeps the flag.
- "Today" is the local day in `Schedule.timezone`, which the owner sets in the "What to send" card (the browser suggests its zone while it is still UTC).

## Rules (each has a test in `streaks/tests/`)

The job is `services.send_today(account, schedule)`: take the lock, check the inbox, send. Rules 2 to 5, 7 (lock) and 8 apply to it, so they hold for Send now and for the worker alike. Rules 1 and 6 belong to the worker only (`run_account`).

1. The worker sends nothing when the schedule is off or before `send_time` in its time zone. Send now ignores both.
2. The inbox is checked first; only chats a check made in the last 10 minutes saw **with a streak** are sent to.
3. A chat gets at most one successful send per local day.
4. A failed chat is retried on later rounds, at most 3 failures per day.
5. A sticker that can't be sent falls back to the emoji when `emoji_fallback` is on; the `Send` row says `sent_emoji` and keeps the reason. With it off, the send is `failed`.
6. Once nobody is left to send to, `last_done_day` is set and the worker stops touching TikTok until tomorrow. Saving the schedule clears it.
7. A failed check backs off 5 minutes; two runners never send at once (lock per account).
8. 4 to 9 seconds of pause between sends.

## Send now

**Since 2026-11-04 the Send now button on the pages (dashboard hero, Streaks) is one button that sends from the laptop** (`assets/js/send-all.js`, [change note](../../changes/2026/2026-11-04-one-send-now-button.md)); the server-side flow below has no page that starts it.

`views.send_now` (POST, login required) calls `runs.start(account)`: it creates a `SendRun` and starts a daemon thread (`runs.launcher`), then returns at once. The thread runs `runs.execute`, which calls `send_today`, records `done` or `failed` with a safe summary (`TikTokError.user_message`, or a generic text for anything unexpected), and closes its database connection. Chromium is started only inside the connector's first use and closed in a `finally`.

The Send now card polls `send-now/status/` every 2 s (htmx) while the run is going; when it ends, the response carries `HX-Refresh` so the lists reload. Result rows per chat: sent, sent as emoji, failed (with the safe error), skipped (already sent today, or out of retries). Pressing the button during a run just shows the run. Not connected: the card links to the TikTok tab.

The time zone, kind, emoji and fallback are saved from the **What to send** section of Settings (`send_settings`, which redirects to `/inbox/tiktok/#sending`) on the same `Schedule` row. The dashboard keeps the hero, the four figures, Top streaks and the Send now card.

## Schedule (no page for now)

The Auto-reply page, its tab and its form were removed on 2026-11-04 while the owner works on the feature (see the backlog). The model, the worker, the cron endpoint and `SCHEDULE_ENABLED` (env, default false) stay, so `run_all` still honours an enabled schedule when the worker or cron runs.

## Cron endpoint (free plan)

`streaks/cron.py`: `POST /streaks/cron/run/` with `Authorization: Bearer <CRON_SECRET>` starts `run_all()` in a thread under a `cron-run` lock and answers 202 at once (404 when the secret is unset, 403 when wrong, 200 "schedule is off" while `SCHEDULE_ENABLED` is false). A GitHub Actions timer calls it every 30 minutes ([deployment](deployment.md#automatic-sending-on-the-free-plan)). Calling it often is safe: `run_all` keeps rules 1 and 6.

## Alerts (optional)

`streaks/alerts.py` holds signal receivers; `core/notify.py` posts to Telegram when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set. Alerts: an account error such as a sign-out (`TikTokAccount.last_error` saved non-empty), a chat's third failed send of the day, and a streak that drops from N to 0 in a check. Each is sent after commit and at most once per account, kind and key per UTC day (dedupe in the shared database cache). A chat that only disappears from a check (zeroed by a bulk update) sends no alert.

## Worker (optional)

`manage.py streak_run` loops every 60 s calling `run_all()`; `--once` runs one round. It works whether or not `SCHEDULE_ENABLED` is set (it only acts on schedules that are enabled). On Render it is a paid worker service, left out of `render.yaml` ([deployment](deployment.md)).

## Why an emoji fallback

A streak survives any message from both sides in a day; the goal is not to lose it. A sticker needs the sticker panel, the most fragile part of TikTok's page, so a failed sticker sends the emoji and the log says so, instead of silently losing the streak.
