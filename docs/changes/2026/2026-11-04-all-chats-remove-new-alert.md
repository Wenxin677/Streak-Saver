# Read every chat, remove chats without a streak, alert on new chats
- Date: 2026-11-04
- Type: feat
- Related: [ADR-0009](../../decisions/ADR-0009-connect-reads-chats-in-laptop-browser.md)

## Problem
Connect found only about 32 chats when the owner had more. There was no way to drop chats that never have a streak, and nothing said when a new chat showed up.

## Approach (and alternatives rejected)
- **All chats.** The scan (`laptop/scan.py`) now reads the visible rows after every scroll step and keeps them by chat key, so chats are kept even if TikTok drops rows that scrolled out of view. It scrolls the nearest scrollable parent of the last row (no class name needed), waits 5 quiet rounds of 1 s instead of 2 rounds of 0.8 s before stopping, and the cap is 1000 chats. The site's import limits rose to match (`MAX_IMPORT` 1000, body 2 MB). Rejected: only raising the caps (would not fix a list TikTok loads slowly or virtualizes).
- **Remove.** `Conversation.removed` (migration 0007). A **Remove** button shows on chats without a streak (picker and Streaks page; hidden in the picker while Streak is ticked). The row is hidden and an Undo bar counts down 5 seconds (`assets/js/remove-chat.js`); the removal is sent to `POST /inbox/remove/<pk>/` only when the timer runs out, so closing the page in that time removes nothing. The server refuses a chat with a streak. The row stays hidden in the database so a later read does not add the chat back. Rejected: deleting the row (a rescan would bring it back).
- **New-chat alert.** `Conversation.is_new` is set for a chat first seen on a read after the first one, and cleared when the owner saves the picker. The import reply carries `new`; the Connect message and the automatic read toast say how many are new; the Streaks page shows a banner linking to the picker; the picker tags them New. Telegram was not used (owner chose the in-app alert).

## Files touched
`laptop/scan.py`, `inbox/models.py`, `inbox/migrations/0007_conversation_removed_is_new.py`, `inbox/services.py`, `inbox/views.py`, `inbox/urls.py`, `streaks/services.py`, `streaks/views.py`, templates (`base`, `inbox/edit`, `inbox/inbox`), `assets/js/remove-chat.js`, `laptop.js`, `autoread.js`, `app.css`, `inbox/tests/test_remove_new.py`, `inbox/tests/test_import.py`, docs.

## Verification (commands run + results)
- ruff check and format clean; `makemigrations --check` clean; see the test result in the hand-off message.
- Not verified: the scan against the real TikTok page (no account; the 32-chat cause is a best guess: slow loading or a virtualized list), the Undo bar in a browser.

## Follow-ups
- A chat removed after the 5 seconds cannot be brought back from the page; clear `removed` in the admin. Add a "Removed chats" restore list if that matters.
