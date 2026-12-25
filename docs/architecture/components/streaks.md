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

A streak survives any message from both sides in a day; the goal is not to lose it. A sticker needs the sticker panel, the most fragile part of TikTok's page, so a failed sticker sends the emoji and the log says so, instead of silently losing the streak. Once the sticker may have been clicked, no emoji follows, even if the send cannot be confirmed ([ADR-0020](../../decisions/ADR-0020-never-send-a-chat-twice.md)).

## Send only to the waiting chats (2026-12-02)

`views.home` passes `waiting_chats` / `waiting_handles` (streak chats not sent today and not paused). The dashboard has a menu beside Send now and a button in Nyro's bubble that send to just those chats: `data-send-only` (one handle) and `data-send-only-list` (a JSON node of handles) in `assets/js/send-all.js`, which start the same run as Send now. Send now still offers every streak chat. See the [change note](../../changes/2026/2026-12-02-send-only-to-waiting-chats.md).

## Dashboard notices from stored state (2026-11-27)

`views.home` also passes `new_chats` (new, not removed, no pending rename, not a notification row; first 5, `new_more` counts the rest), `changed_chats` (`renamed_at` set, newest first) and `not_found_chats` (`not_found_at` set, with a streak, with `candidates`). New chats and Chat not found are compact cards in `templates/streaks/dashboard.html`: New chats posts to `inbox:mark_streak` with `back=home`, Chat not found has a Dismiss button, and Chat not found has a Read my chats button (`data-read-now`). Changed is not a card: its notices render as hidden Dismiss forms that `assets/js/change-toasts.js` shows as pop-ups, and closing one posts its form with `fetch` (see the [pop-up change note](../../changes/2026/2026-12-02-change-notices-as-popups.md)). They are independent of the "Same person?" card. "Next up" is still hidden while that card shows (an existing test asserts it). See the [change note](../../changes/2026/2026-11-27-dashboard-shows-new-renamed-missing-chats.md).

## Nyro on the dashboard

The dashboard is built around Nyro, the 3D streak keeper drawn by `assets/js/streak-pet.js` (plain WebGL 2, no library). Nyro is also the name of the laptop helper: the model is the face of the same bot. `services.pet_mood(replied, waiting)` turns today's sends into a mood (asleep, chilly, happy, idle) and a heat from 0 to 1 that the view writes into `data-heat`; the script only draws it. The stage (`.pet-stage`) fills the height of the window beside a column with today's count and a tracker of the current week (Monday to Sunday) with a flame on each day something was sent, a "Next up" block for the chat most at risk (replaced by a "Same person?" card while a rename suggestion waits, see [inbox](inbox.md)), the top three streaks and Nyro's level with the last seven days; the sign-in page shows Nyro at full heat in a calm living room (`data-room="login"`: desk with a laptop, sideboard, lamp, plants and a pouf, no bed or fire), see the [change note](../../changes/2026/2026-11-18-nyro-sign-in-living-room.md). The model's size follows the height of its box, so the CSS places the shadow, glow and "z"s in `cqh` units. `services.pet_level(best_streak)` gives Nyro's level (Spark to Legend; `data-level`, one circling ember each) and `services.week_tracker` the current week for the Today card. Nyro moves on its own, and answers a click, a fling, stroking and the Wave, Spin and Cheer buttons (`data-pet-act`). See the change notes: [flame, moves and level](../../changes/2026/2026-11-11-nyro-flame-moves-settings-tabs.md), [the model](../../changes/2026/2026-11-10-ember-look-and-streak-pet.md) and [the laptop layout and the Nyro name](../../changes/2026/2026-11-10-laptop-redesign-nyro.md).

## Send and read all accounts (2026-12-13, helper version 36; sends may go two at once since 2026-12-14)

[ADR-0018](../../decisions/ADR-0018-send-and-read-all-accounts-from-the-page.md), [change note](../../changes/2026/2026-12-13-all-accounts-send-read.md). Unverified against the real site: several accounts sent from one laptop in a row, TikTok's reaction, no real helper run, the layout not seen on real laptops.

- **Send list.** `GET /streaks/send-list/<pk>/` (`views.send_list`, `streaks:send_list`; login, GET only, `never_cache`) returns `{account, profile, label, linked, handles, emoji}` for one of the caller's own accounts (404 for any other) from `services.send_all_context` (`send_handles`, `emoji_only`). It writes nothing. `home` also passes `accounts` and `max_accounts` to the dashboard.
- **Accounts box** (`templates/streaks/_accounts.html`, top of `.dash-side`, drawn with 2 or more accounts): one row per account with a status line (`data-account-status`), a progress ring (`data-account-ring`, `aria-hidden`), a switch button for the other accounts (inline `hx-post` with `inline=1`, `hx-swap="none"`, `aria-label="Use <label>"`), "In use" text and `aria-current` on the account in use, "Add account" under `MAX_ACCOUNTS`, and a polite live region (`data-run-all-live`).
- **Dashboard card** (`.pet-cta` in `templates/streaks/dashboard.html`): with 2 or more accounts a `data-run-all` block with a "Send to" fieldset (one checkbox per linked account, all ticked, on one row), a filled Send all (becomes an outlined Stop all while a list runs), Read all and Resume (shown only when a list is paused; the buttons are an equal 2 or 3 column grid), and a one-line hint that Read all reads every account. The block is hidden by CSS and by `run-all.js` when fewer than 2 linked accounts have a checkbox.
- **Run all** (`assets/js/run-all.js`): the page drives the list. For each account (the order the page shows, which is by `pk`; Read all uses every linked account) it calls `window.nyroSendFor` (`send-all.js`, after fetching the send list; an account with nothing to send is skipped as "Nothing to send") or `window.nyroReadFor` (`autoread.js`), with `ACCOUNT_GAP_MS` = 5000 between accounts. Both resolve `{ok, kind}`, kind `""`, `signin`, `check`, `busy`, `stopped` or `error`. `busy` is retried 3 times, 10 s apart, then the list pauses; `signin`, `check` and `error` pause it; `stopped` ends it. Resume is by hand and starts from the paused account. The list is saved in `localStorage` `nyroRunAll` (`{kind, queue, index, paused, savedAt}`), dropped after 12 hours, offered as Resume after a reload and never started by itself. While a list runs `GET /status` is polled every 2 s (every 10 s while visible and idle) to fill the rows from `busy`, `progress` and the warm entries. Text is set with `textContent`.
- **Progress in Send now.** While this account sends, the button shows "Sending N of M" with a fill (`--fill`); while another account runs it is disabled with "Nyro is busy".
- **Two accounts at once (2026-12-14, helper version 37; [ADR-0019](../../decisions/ADR-0019-send-two-accounts-together.md), [change note](../../changes/2026/2026-12-14-send-two-accounts-together.md)).** Send all only. `run-all.js` runs together when `kind === "send"`, the helper reports `can_send_together === true` and `localStorage` `nyroRunTogether` is not `"off"` (no button for it yet); decided once per start (`r.together`). `pump` starts up to `TOGETHER_MAX` = 2 accounts in queue order, `ACCOUNT_GAP_MS` apart, and takes the next account when a slot frees. `r.currents` holds the running accounts; `r.index` stays the first account not finished, so the saved `nyroRunAll` shape is unchanged. A pause (`signin`, `check`, `error`, `busy` after retries) starts nothing new, lets the running account end, then pauses on the first paused account in queue order; resume skips an account already finished. Stop all sends one `POST /stop` with no body. Rows read their own account's entry in `/status` `runs`. `attempt()` passes `together: true`. `send-all.js` `startTogether` makes one job per account: `POST /run` with `together: true`, then polls `/status` every 2 s for its `runs` entry by the `run` id, posts its own send log, shows no toast, and is kept in `sessionStorage` `sendRunsTogether` so `adopt()` records it once after a reload; Send now buttons are blocked ("Nyro is busy", or "Sending x of y" for the account's own job) while a together job runs. Read all, an older helper and the off switch keep one after the other. **Unverified: TikTok's reaction to two accounts at once.**
- **Not here.** No helper-side queue, no auto-resume, no several windows for one account ([backlog](../../backlog.md)).
