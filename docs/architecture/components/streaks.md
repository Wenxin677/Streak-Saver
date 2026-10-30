# Streaks (schedule and daily send)

Built 2026-10-30. Code: `streaks/`.

## Data

- `Schedule` (one per account): `enabled`, `send_time` and `timezone` (the owner's), `kind` (sticker or emoji), `text` (the emoji), `emoji_fallback`, `last_done_day`.
- `Send`: one try for one chat on one local day: `sent`, `sent_emoji` or `failed`, a safe error text, the streak length at the time.

## Rules (each has a test in `streaks/tests/test_services.py`)

1. Nothing is sent when the schedule is off or before `send_time` in its time zone.
2. The inbox is checked first; only chats a check made in the last 10 minutes saw **with a streak** are sent to.
3. A chat gets at most one successful send per local day.
4. A failed chat is retried on later rounds, at most 3 failures per day.
5. A sticker that can't be sent falls back to the emoji when `emoji_fallback` is on; the `Send` row says `sent_emoji` and keeps the reason. With it off, the send is `failed`.
6. Once nobody is left to send to, `last_done_day` is set and the worker stops touching TikTok until tomorrow. Saving the schedule clears it.
7. A failed check backs off 5 minutes; two runners never send at once (lock per account).
8. 4 to 9 seconds of pause between sends.

## Worker

`manage.py streak_run` loops every 60 s calling `run_all()`; `--once` runs one round. On Render it is the worker service ([deployment](deployment.md)).

## Why an emoji fallback

A streak survives any message from both sides in a day; the goal is not to lose it. A sticker needs the sticker panel, the most fragile part of TikTok's page, so a failed sticker sends the emoji and the log says so, instead of silently losing the streak.
