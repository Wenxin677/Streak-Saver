# Inbox (TikTok)

Built 2026-10-30; the server-side connection was removed 2026-11-04 ([ADR-0010](../../decisions/ADR-0010-remove-server-side-tiktok.md)). Code: `inbox/`.

## Connecting

TikTok has no public API for messages, so a browser window on the owner's laptop acts as the owner. The site holds **no** TikTok login, cookie or session; there is no `session` column ([ADR-0001](../../decisions/ADR-0001-tiktok-via-browser.md), [ADR-0009](../../decisions/ADR-0009-connect-reads-chats-in-laptop-browser.md)).

The Settings page (`inbox:connection`, "Settings" in the nav) has its sections as tabs across the top, beside a glance column (`assets/css/settings.css`, scoped to `.set`, drawn with the tokens of `app.css`): **TikTok** (Connect, the read-on-open switch, the setup download), **What to send**, and **Laptop helper** (Run on my laptop, Test run, the helper token, Close helper).

**Connect** asks the laptop helper to scan: it opens a visible Chrome/Edge/Chromium window on TikTok's Messages page with its own profile folder, the owner signs in once, the list is scrolled to the end and read with `selectors.READ_ROWS`, and the page posts it to `POST /inbox/import/` (`services.import_chats`: at most 1000 chats, 2 MB, fields cut to 200/200/300 characters, own account only, CSRF required). `TikTokAccount.linked` is true once `connected_at` is set. Details: [laptop bot](laptop-bot.md).

Then the picker (the All chats tab on the Streaks page; it posts to `inbox:edit`) ticks the streak chats; with the form's `picker` field the ticks decide (a tick with no days keeps the old count or starts at 1, no tick clears the streak), without it the days number decides. Picked streaks are `streak_manual` and survive a later scan.

A user can link up to five TikTok accounts (`TikTokAccount.owner` is a `ForeignKey`; `label` is the account's name, `profile` is its laptop browser-folder key, empty for the first account).

**Account name (2026-11-18).** The import request carries `me`, the signed-in TikTok @name the helper read. `services.sync_label` accepts 2 to 24 characters of `A-Za-z0-9_.` (after an optional "@"), refuses a name equal to a chat's handle in the same read or to another of the owner's account labels, and otherwise sets `label` to "@name". Add another account (`services.add_account`) with a blank name gives "Account N" (N from 2); a name typed is still used. The next Connect renames it. See the [change note](../../changes/2026/2026-11-18-read-progress-renames-not-found-own-name.md). The **TikTok accounts** section of Settings adds, switches and removes them (`inbox:account_add`, `account_switch`, `account_remove`, POST only, own accounts only). The active account is kept in the browser session (`services.selected_account`; a stale or foreign value falls back to the first account). Chats, streaks, send settings (`Schedule`) and send history belong to one account; adding an account clears nothing. The page tells the import and send-log endpoints which account it was drawn for (`account` in the JSON body, `services.account_named_in`), so switching in another tab cannot send a chat list to the wrong account. Removing an account deletes its chats and send history; the last account cannot be removed.

## Removing chats, new chats

Every chat on the Streaks page has a **Has a streak / Not a streak** button (`services.mark_streak`, `POST /inbox/streak/<pk>/`): a marked chat starts at 1 day or keeps its days and is `streak_manual`. A chat's name is never an activity line ("You sent a sticker") or a copy of the last message: `READ_ROWS` and `scan.display_name` fall back to the @name or profile link.

A chat without a streak can be removed (`Conversation.removed`, `services.remove_chat`, `POST /inbox/remove/<pk>/`); the page waits 5 seconds for an Undo before sending it, a streak chat is refused, and a removed chat stays hidden after later reads. A chat first seen on a read after the first one is `is_new` until the owner saves the picker; the import reply's `new` count drives the toasts and the Streaks page banner. See the [change note](../../changes/2026/2026-11-04-all-chats-remove-new-alert.md).

## Storing chats

`services._store(account, chats)` (called by `import_chats`): one `Conversation` per chat (`handle` is the profile @name, else the display name), `streak_days` from a badge if the page had one (it does not today), `checked_at` set. Chats with a streak that a non-empty read did not list are set to 0 days, except streaks the owner picked (`streak_manual`). `send_paused` is owner state and survives a read.

Chats gone from TikTok: each non-empty read adds 1 to `Conversation.missed_reads` of every visible chat it did not list and resets listed chats to 0 (`_drop_missing`). A chat with no streak is hidden on its first miss, a chat with a streak (badge or typed in) on its second miss in a row. Hidden = `removed=True`, no streak, not new, no "not found" notice; the row is kept. A chat a visible chat points to with `rename_of` is not hidden. A hidden chat with `missed_reads > 0` is restored when a read lists it again; one the owner removed (`remove_chat`, `missed_reads = 0`) stays hidden. An empty read changes nothing. A partial import (`partial: true` in the import body, [ADR-0014](../../decisions/ADR-0014-partial-reads-never-hide-a-chat.md); nothing sends it yet) skips `_drop_missing` and `hide_non_chats`, makes no new rename suggestion, and moves unlisted visible chats down behind the listed ones; it still sets `checked_at` and restores listed hidden chats.
**Names, not messages (2026-12-03).** The scan leaves out rows whose name was guessed from their text (see [laptop-bot](laptop-bot.md)), and `READ_ROWS` never reads "message request accepted" or "you can start chatting" as a name. A fake chat stored by an earlier read is not listed by the fixed scan, so `_drop_missing` hides it on the next read (no server change was needed). See the [change note](../../changes/2026/2026-12-03-chat-names-not-messages.md). Selectors remain unverified against real TikTok markup.

A chat is matched to its stored row by `tiktok_id` (TikTok's permanent number, read by the scan from the page's JSON; empty when not found), then by `handle`. A contact who renames keeps the row, streak and history. When no number is known, a new chat that shares a picture file or last message with exactly one missing older chat gets `rename_of`, and the owner is asked (`confirm_rename`, `dismiss_rename`); see the [change note](../../changes/2026/2026-11-06-chats-survive-renames.md). The number keys are unverified against the real page.

**Same person? (2026-11-18).** `services.rename_suggestions` lists the pairs `(older, new)`, longest streak first. Matching is by picture first (`_identifying`: a picture file shared by three or more chats is ignored, as the default avatar is), then by the last message only when no picture matches. A pair with the same TikTok number or @name and a changed display name is not asked: `import_chats` records it in `changed` and the page shows "X is now Y". On the dashboard the first suggestion replaces "Next up" as a "Same person?" card (Yes same person = `confirm_rename`, which merges; No = `dismiss_rename`). The Streaks page also lists suggestions (Yes, keep the streak / Not the same). Dismissing sets `rename_of` to null and `is_new` to false, so the chat is not asked again, also after a send.

**Chat not found (2026-11-18).** After a send, `services.not_found_candidates` takes the streak chats the helper could not find (`missing`) and returns for each up to 3 candidates (other own chats, same picture, else same non-empty last message; differing TikTok numbers are different people; at most 20 chats). A missing chat with exactly one candidate that is a new chat without a streak gets `rename_of` only when the latest read did not list the missing chat, so the dashboard card asks the owner. Nothing is merged on a send. The Sends reply (`POST /inbox/sends/`) returns `missing: [{pk, name, candidates: [{pk, name}]}]`; the page shows a "Chat not found" pop-up (`assets/js/send-all.js`) with Yes, read my chats (`nyroReadNow()`), Open dashboard and Close. There is no skip state yet ([backlog](../../backlog.md)).

**Server-side notices (2026-11-27).** The pop-ups are lost on reload, so the same facts are stored on `Conversation` (migration `0010`) and the dashboard reads them. `not_found_at` is set by `not_found_candidates` for the streak chats in `missing`; it is cleared when a read lists the chat (`_store`), a send to it works (`streaks.services.record_laptop_sends`), the chat is removed, or the owner dismisses it (`POST /inbox/notfound/<pk>/dismiss/`). `renamed_from` and `renamed_at` are set by `_store` (`_change_notice`) when a matched chat's name differs (`renamed_from` is the old name, kept as the ORIGINAL through further renames; a change back clears it) or its picture file differs (`picture_file`, so the size and expiry in a TikTok link are not a change; `renamed_from` stays empty). Dismissed by `POST /inbox/change/<pk>/dismiss/`. Both dismiss views are account-scoped (404 for another account's chat) and honour `back=home`. `services.look_alikes_for` gives the dashboard up to 3 look-alikes without creating rename suggestions.

Profile pictures are kept only when `clean_avatar` accepts the link (https, TikTok image hosts).

## Streak detection

`selectors.READ_ROWS` runs over every chat row in the page. The streak badge is a small element of its own holding only a flame and a number. The script **skips the name, @name and last-message elements** and returns the first remaining element whose text (or image alt) is exactly flame plus number. `streak.parse_badge()` turns that text into days; text with anything around the flame and number is not a badge (a contact typing "🔥 99" cannot create a streak). The script is tested in a real Chromium on a page shaped like the inbox (`inbox/tests/test_browser_page.py`).

## Streaks set by hand, waiting for a reply, groups

TikTok's web page shows no streak, so the **Set streaks** page (`inbox:edit`) lists every chat from the last read. The owner ticks the chats with a streak (days optional), ticks **Group** for group chats, and ticks "They sent a video, I haven't replied" where it applies. `services.set_streaks` saves it for the owner's own chats only; a value that is not a whole number from 0 to 9999 saves nothing.

- `awaiting_reply` shows the flame grey (`.flame.dim`) and the state "Waiting for your reply". A read sets it for an unread chat whose last-message line mentions a video (text guess, unverified); only a successful send or the owner clears it, so the flame lights up after the app replies.
- Group chats show a **Group** tag (set by hand).

## Not verified against the real TikTok

No TikTok account was available when this was built. The selectors in `selectors.py` are best guesses. Treat the first real Connect as a test.
