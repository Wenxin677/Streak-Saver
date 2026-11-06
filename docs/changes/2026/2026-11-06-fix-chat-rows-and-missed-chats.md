# Streaks list layout, and chats passed over during Send now
- Date: 2026-11-06
- Type: fix
- Related: [laptop bot](../../architecture/components/laptop-bot.md), [background send and pick chats](2026-11-06-background-send-and-pick-chats.md)

## Problem
1. The tick box added to each streak chat made a fourth item in a three-column row, so every row wrapped: the name sat alone on the right and the flame, "Sent today" and the buttons fell onto a second line, overlapping each other.
2. Send now reported "2 could not be sent" for chats that were in the inbox.

## Cause
Chats with no profile link are found by name, and their picture is remembered the first time it is seen so that two chats with the same name can be told apart. The sender then skipped any row whose picture link no longer matched the remembered one. TikTok signs picture links and draws the list again after a send, so the link of a chat not yet sent can change mid-run; that chat was then skipped on every pass and reported as not sent.

## Approach
- Pictures are compared by the file path up to `~` (`sender.picture`), ignoring the signature query, the host and the size suffix.
- Matching by picture is used only for names that more than one chat has (a `name#2` key was seen in this run). A chat with a name of its own is found by its name.
- The "could not be sent" toast names the chats (up to five) and says to press Send now again, then Read chats if they still fail. `POST /inbox/sends/` now also returns `failed_names` (only the account's own chats), so no names are added to the page; the toast is plain text.
- Layout: rows with a tick box get a four-column grid (`.convo.pickable`); the flame tag and the status never wrap. On phones the flame, status and buttons sit under the name instead of a tall column. A ticked row is highlighted. The line under Send now is centred.
- Helper version 16 (version 15 is the unnamed-chats change merged just before).

## Files touched
`laptop/sender.py`, `laptop/helper.py` (version), `laptop/test_sender.py`, `inbox/views.py`, `inbox/tests/test_import.py`, `inbox/tests/test_accounts.py`, `templates/inbox/inbox.html`, `assets/js/send-all.js`, `assets/css/app.css`.

## Verification
- New test `test_a_chat_whose_picture_link_changes_is_still_sent` failed before the fix (only the first chat was sent) and passes after it; `test_a_picture_is_the_same_whatever_its_signature_size_or_host` covers the comparison. The same-name tests still pass.
- `test_the_chats_not_sent_come_back_by_name`: failed chats are returned by name, unknown handles left out.
- `DEBUG=1 uv run python manage.py test`: all OK; `ruff check .` and `ruff format --check .`: clean.
- Streaks page rendered in Chromium at 1000 px and 390 px wide with six streak chats: one line per row on desktop, two lines on a phone, no sideways scroll.

## Not verified
- That changing picture links were the cause of the user's two missed chats: there is no run log from the real account. Other causes (a chat renamed since the last Read chats, a chat no longer in the inbox) still end as "could not be sent", now with the chat's name shown.
- The toast text in a real send.
