# Inbox (TikTok)

Built 2026-10-30; the server-side connection was removed 2026-11-04 ([ADR-0010](../../decisions/ADR-0010-remove-server-side-tiktok.md)). Code: `inbox/`.

## Connecting

TikTok has no public API for messages, so a browser window on the owner's laptop acts as the owner. The site holds **no** TikTok login, cookie or session; there is no `session` column ([ADR-0001](../../decisions/ADR-0001-tiktok-via-browser.md), [ADR-0009](../../decisions/ADR-0009-connect-reads-chats-in-laptop-browser.md)).

The Settings page (`inbox:connection`, "Settings" in the nav) has its sections as tabs across the top, beside a glance column,, (`assets/css/settings.css`, scoped to `.set`, drawn with the tokens of `app.css`): **TikTok** (Connect, the read-on-open switch, the setup download), **What to send**, and **Laptop helper** (Run on my laptop, Test run, the helper token, Close helper).

**Connect** asks the laptop helper to scan: it opens a visible Chrome/Edge/Chromium window on TikTok's Messages page with its own profile folder, the owner signs in once, the list is scrolled to the end and read with `selectors.READ_ROWS`, and the page posts it to `POST /inbox/import/` (`services.import_chats`: at most 1000 chats, 2 MB, fields cut to 200/200/300 characters, own account only, CSRF required). `TikTokAccount.linked` is true once `connected_at` is set. Details: [laptop bot](laptop-bot.md).

Then the picker (the All chats tab on the Streaks page; it posts to `inbox:edit`) ticks the streak chats; with the form's `picker` field the ticks decide (a tick with no days keeps the old count or starts at 1, no tick clears the streak), without it the days number decides. Picked streaks are `streak_manual` and survive a later scan.

A user can link up to five TikTok accounts (`TikTokAccount.owner` is a `ForeignKey`; `label` is the owner's name for it, `profile` is its laptop browser-folder key, empty for the first account). The **TikTok accounts** section of Settings adds, switches and removes them (`inbox:account_add`, `account_switch`, `account_remove`, POST only, own accounts only). The active account is kept in the browser session (`services.selected_account`; a stale or foreign value falls back to the first account). Chats, streaks, send settings (`Schedule`) and send history belong to one account; adding an account clears nothing. The page tells the import and send-log endpoints which account it was drawn for (`account` in the JSON body, `services.account_named_in`), so switching in another tab cannot send a chat list to the wrong account. Removing an account deletes its chats and send history; the last account cannot be removed.

## Removing chats, new chats

Every chat on the Streaks page has a **Has a streak / Not a streak** button (`services.mark_streak`, `POST /inbox/streak/<pk>/`): a marked chat starts at 1 day or keeps its days and is `streak_manual`. A chat's name is never an activity line ("You sent a sticker") or a copy of the last message: `READ_ROWS` and `scan.display_name` fall back to the @name or profile link.

A chat without a streak can be removed (`Conversation.removed`, `services.remove_chat`, `POST /inbox/remove/<pk>/`); the page waits 5 seconds for an Undo before sending it, a streak chat is refused, and a removed chat stays hidden after later reads. A chat first seen on a read after the first one is `is_new` until the owner saves the picker; the import reply's `new` count drives the toasts and the Streaks page banner. See the [change note](../../changes/2026/2026-11-04-all-chats-remove-new-alert.md).

## Storing chats

`services._store(account, chats)` (called by `import_chats`): one `Conversation` per chat (`handle` is the profile @name, else the display name), `streak_days` from a badge if the page had one (it does not today), `checked_at` set. Chats with a streak that a non-empty read did not list are set to 0 days, except streaks the owner picked (`streak_manual`). `send_paused` is owner state and survives a read.

A chat is matched to its stored row by `tiktok_id` (TikTok's permanent number, read by the scan from the page's JSON; empty when not found), then by `handle`. A contact who renames keeps the row, streak and history. When no number is known, a new chat that shares a picture file or last message with exactly one missing older chat gets `rename_of`, and the Streaks page asks the owner (`confirm_rename`, `dismiss_rename`); see the [change note](../../changes/2026/2026-11-06-chats-survive-renames.md). The number keys are unverified against the real page.

Profile pictures are kept only when `clean_avatar` accepts the link (https, TikTok image hosts).

## Streak detection

`selectors.READ_ROWS` runs over every chat row in the page. The streak badge is a small element of its own holding only a flame and a number. The script **skips the name, @name and last-message elements** and returns the first remaining element whose text (or image alt) is exactly flame plus number. `streak.parse_badge()` turns that text into days; text with anything around the flame and number is not a badge (a contact typing "🔥 99" cannot create a streak). The script is tested in a real Chromium on a page shaped like the inbox (`inbox/tests/test_browser_page.py`).

## Streaks set by hand, waiting for a reply, groups

TikTok's web page shows no streak, so the **Set streaks** page (`inbox:edit`) lists every chat from the last read. The owner ticks the chats with a streak (days optional), ticks **Group** for group chats, and ticks "They sent a video, I haven't replied" where it applies. `services.set_streaks` saves it for the owner's own chats only; a value that is not a whole number from 0 to 9999 saves nothing.

- `awaiting_reply` shows the flame grey (`.flame.dim`) and the state "Waiting for your reply". A read sets it for an unread chat whose last-message line mentions a video (text guess, unverified); only a successful send or the owner clears it, so the flame lights up after the app replies.
- Group chats show a **Group** tag (set by hand).

## Not verified against the real TikTok

No TikTok account was available when this was built. The selectors in `selectors.py` are best guesses. Treat the first real Connect as a test.
