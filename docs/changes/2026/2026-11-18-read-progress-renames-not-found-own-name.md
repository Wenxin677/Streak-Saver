# Read progress, same-person card, chat-not-found pop-up, own @name
- Date: 2026-11-18
- Type: feat
- Related: [inbox](../../architecture/components/inbox.md), [laptop bot](../../architecture/components/laptop-bot.md), [chats survive renames](2026-11-06-chats-survive-renames.md), [backlog](../../backlog.md)

## Problem
- While Nyro read the chats on its own (on site open), the dashboard showed no sign of progress.
- A rename was only asked on the Streaks page, and the dashboard's "Next up" block did not ask at all.
- Send now sent to a streak chat that TikTok's list did not show, and the owner was not told which chat was missing or where it might have moved.
- Each send paused 2.5 s between chats and waited a fixed 1 s for the emoji, so long lists were slow.
- The account's name was whatever the owner typed, not the TikTok @name Nyro was signed in as.

## Approach
- **Read progress.** The helper's `GET /scan` reports `found` (chats read so far). `assets/js/autoread.js` draws a bar as `found / known`, where `known` is the number of chats from the last read; the bar is capped at 95% until the save finishes, and is a moving bar when nothing is known. `window.nyroReadNow()` lets the dashboard start a read.
- **Same person?** When a rename suggestion exists, the dashboard shows a "Same person?" card (old name, new name, Yes same person / No) in place of "Next up". Matching is by profile picture first. A picture shared by three or more chats (the default avatar) is ignored. The last message is used only when no picture matches. A certain match (same TikTok number or @name) with a changed display name is not asked: a toast says "X is now Y". Dismissing a pair marks the new chat reviewed (`is_new` false), so it is not asked again, also after a send.
- **Chat not found.** The helper reports `missing_handles` (a subset of the failed chats) only after a sweep that truly reached the end of the list. A chat Nyro has never met gets at most one extra pass, so a chat that jumped to the top is still found. The sends reply carries `missing: [{pk, name, candidates}]`, picture-first with the same last-message fallback. A single new candidate with no streak becomes a rename suggestion only when the missing chat was not in the latest read, so the owner is asked on the dashboard. The page shows a "Chat not found" pop-up with the possible matches and the buttons Yes, read my chats / Open dashboard / Close.
- **Send speed.** The pause between chats drops from 2.5 s to 1.5 s. A mid-list scroll step waits 0.4 s (the full wait applies at the end of the list). The emoji is confirmed by the message-count poll instead of a fixed 1 s wait. Helper version 21.
- **Own @name.** The helper reads the signed-in @name from the profile link in the page's navigation. The import request carries it as `me`. `services.sync_label` accepts 2 to 24 characters of A-Z, a-z, 0-9, `_` and `.`, refuses a name equal to a chat in the same read or to another of the owner's account labels, and otherwise sets the account label to "@name". Adding an account no longer needs a name: it becomes "Account N".
- **Import reply.** `POST /inbox/import/` also returns `renames` (count of suggestions) and `changed` (display-name changes made by the read).

Rejected:
- A `not_found_at` column to skip chats Nyro cannot find. It needs a schema change, which the owner has not approved. Recorded in the [backlog](../../backlog.md).

## Files touched
- `laptop/helper.py`: `HELPER_VERSION` 21; `/scan` reports `found` and `me`; `missing_handles` in the send result.
- `laptop/scan.py`: `found` callback during a read; signed-in @name read with `READ_ME`.
- `laptop/sender.py`: `PAUSE_MS`, `SHORT_SCROLL_WAIT_MS`, `MAX_PASSES` pass rule for missing chats; emoji confirmed by the message-count poll.
- `inbox/adapters/selectors.py`: `OWN_PROFILE_LINK`, `READ_ME` (the own-name selector is a guess).
- `inbox/services.py`: `rename_suggestions`, `not_found_candidates`, `dismiss_rename` marks the chat reviewed, `sync_label`, `add_account` default name.
- `inbox/views.py`: import reply (`renames`, `changed`, `me`); sends reply (`missing`).
- `inbox/models.py`: comment on `TikTokAccount.label` only (no migration).
- `templates/streaks/dashboard.html`: "Same person?" card replaces "Next up" when a suggestion exists; progress bar while reading.
- `templates/inbox/connection.html`: add-account name is optional.
- `assets/js/autoread.js`: read progress, `nyroReadNow()`, name-change toasts, `me` sent with the read.
- `assets/js/send-all.js`: "Chat not found" pop-up; calls `nyroReadNow()` for "Yes, read my chats".
- `assets/js/laptop.js`: sends `me` with the chat list.
- `assets/css/app.css`: styles for the progress bar and the pop-up.
- Tests: `laptop/test_scan.py`, `laptop/test_sender.py`, `laptop/test_helper_scan.py`, `inbox/tests/test_accounts.py`, `inbox/tests/test_import.py`, `inbox/tests/test_not_found.py`, `inbox/tests/test_rename.py`, `inbox/tests/test_autoread_progress.py`, `streaks/tests/test_views.py`, `streaks/tests/test_missing_popup.py`.

## Verification
- Ruff check and format: clean.
- `makemigrations`: no changes (no schema change).
- `manage.py test inbox streaks`: 346 OK.
- `manage.py test laptop`: 266 OK.
- `manage.py test` (full suite): 624 tests OK.
- Browser behaviour (the card, the pop-up, the progress bar) was driven in Chromium only.

## Not verified
- All TikTok selectors, including the own-name link `OWN_PROFILE_LINK`.
- Real send timings and the 1.5 s pause on TikTok.
- The visual layout of the rename card, the progress bar and the pop-up on a real screen.

## Follow-ups
- Check `OWN_PROFILE_LINK` against the live page at the first real read.
- Backlog rows added: skip state for a chat Nyro cannot find; a scan interrupted by a page reload; the TikTok @name in the header; the "Possible match" wording when several chats are missing.
