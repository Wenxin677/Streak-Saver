# Streaks (the daily send)

Built 2026-10-30; the server-side sending, schedule, worker and cron endpoint were removed 2026-11-04 ([ADR-0010](../../decisions/ADR-0010-remove-server-side-tiktok.md)). Code: `streaks/`.

## What the server does

Nothing is sent from the server. The one **Send now** button (dashboard hero and Streaks page; `assets/js/send-all.js`, [change note](../../changes/2026/2026-11-04-one-send-now-button.md)) asks the laptop helper to send the message to every streak chat, in the signed-in TikTok window, and then posts the result to `POST /inbox/sends/`, which calls `streaks.services.record_laptop_sends`. The server decides **who is still to be sent to** (`services.pending`, via `send_all_context`) and **keeps the log**.

## Data

- `Schedule` (one per account): now only the send settings: `kind` (sticker or emoji; **emoji by default**, the fire emoji), `text` (the emoji), `emoji_fallback`, and `timezone` (the owner's; "today" is that zone's day). `enabled`, `send_time` and `last_done_day` are unused leftovers (see the backlog).
- `Send`: one try for one chat on one local day: `sent`, `sent_emoji` or `failed`, a safe error text, the streak length at the time.
- `SendRun` (table kept, unused): from the removed server-side Send now.
- `Conversation.send_paused` (inbox): a chat the owner paused with the Pause button on the Streaks page; it is left out of the list.

## Rules (each has a test in `streaks/tests/test_services.py`)

1. Send now can be pressed any number of times a day; every streak chat that is not paused is offered each time.
2. `MAX_TRIES` (3) only sets when the failure alert fires; it no longer limits sending.
3. A paused chat is left out.
4. `record_laptop_sends` logs only the caller's own chats and ignores other handles.
5. The first good send to a chat on a local day raises its `streak_days` by one (not on failures, not twice a day, not for chats with no streak, at most 9999).

The pause between sends, the sticker-to-emoji fallback and the confirmation of a send are done by the laptop (`laptop/sender.py`).

The time zone, kind, emoji and fallback are saved from the **What to send** section of Settings (`send_settings`, which redirects to `/inbox/tiktok/#sending`).

## Alerts (optional)

`streaks/alerts.py` holds signal receivers; `core/notify.py` posts to Telegram when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set. Alerts: a chat's third failed send of the day, and a streak that drops from N to 0. Each is sent after commit and at most once per account, kind and key per UTC day. A chat that only disappears from a read (zeroed by a bulk update) sends no alert.

## Why an emoji fallback

A streak survives any message from both sides in a day; the goal is not to lose it. A sticker needs the sticker panel, the most fragile part of TikTok's page, so a failed sticker sends the emoji and the log says so, instead of silently losing the streak.

## Send only to the waiting chats (2026-12-02)

`views.home` passes `waiting_chats` / `waiting_handles` (streak chats not sent today and not paused). The dashboard has a menu beside Send now and a button in Nyro's bubble that send to just those chats: `data-send-only` (one handle) and `data-send-only-list` (a JSON node of handles) in `assets/js/send-all.js`, which start the same run as Send now. Send now still offers every streak chat. See the [change note](../../changes/2026/2026-12-02-send-only-to-waiting-chats.md).

## Dashboard notices from stored state (2026-11-27)

`views.home` also passes `new_chats` (new, not removed, no pending rename, not a notification row; first 5, `new_more` counts the rest), `changed_chats` (`renamed_at` set, newest first) and `not_found_chats` (`not_found_at` set, with a streak, with `candidates`). New chats and Chat not found are compact cards in `templates/streaks/dashboard.html`: New chats posts to `inbox:mark_streak` with `back=home`, Chat not found has a Dismiss button, and Chat not found has a Read my chats button (`data-read-now`). Changed is not a card: its notices render as hidden Dismiss forms that `assets/js/change-toasts.js` shows as pop-ups, and closing one posts its form with `fetch` (see the [pop-up change note](../../changes/2026/2026-12-02-change-notices-as-popups.md)). They are independent of the "Same person?" card. "Next up" is still hidden while that card shows (an existing test asserts it). See the [change note](../../changes/2026/2026-11-27-dashboard-shows-new-renamed-missing-chats.md).

## Nyro on the dashboard

The dashboard is built around Nyro, the 3D streak keeper drawn by `assets/js/streak-pet.js` (plain WebGL 2, no library). Nyro is also the name of the laptop helper: the model is the face of the same bot. `services.pet_mood(replied, waiting)` turns today's sends into a mood (asleep, chilly, happy, idle) and a heat from 0 to 1 that the view writes into `data-heat`; the script only draws it. The stage (`.pet-stage`) fills the height of the window beside a column with today's count and a tracker of the current week (Monday to Sunday) with a flame on each day something was sent, a "Next up" block for the chat most at risk (replaced by a "Same person?" card while a rename suggestion waits, see [inbox](inbox.md)), the top three streaks and Nyro's level with the last seven days; the sign-in page shows Nyro at full heat in a calm living room (`data-room="login"`: desk with a laptop, sideboard, lamp, plants and a pouf, no bed or fire), see the [change note](../../changes/2026/2026-11-18-nyro-sign-in-living-room.md). The model's size follows the height of its box, so the CSS places the shadow, glow and "z"s in `cqh` units. `services.pet_level(best_streak)` gives Nyro's level (Spark to Legend; `data-level`, one circling ember each) and `services.week_tracker` the current week for the Today card. Nyro moves on its own, and answers a click, a fling, stroking and the Wave, Spin and Cheer buttons (`data-pet-act`). See the change notes: [flame, moves and level](../../changes/2026/2026-11-11-nyro-flame-moves-settings-tabs.md), [the model](../../changes/2026/2026-11-10-ember-look-and-streak-pet.md) and [the laptop layout and the Nyro name](../../changes/2026/2026-11-10-laptop-redesign-nyro.md).
