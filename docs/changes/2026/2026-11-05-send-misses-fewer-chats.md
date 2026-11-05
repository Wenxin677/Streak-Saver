# Send now misses fewer chats
- Date: 2026-11-05
- Type: fix
- Related: [send in one pass](2026-11-05-send-in-one-pass-down-the-inbox.md)

## Problem
Out of 52 streak chats, about 3 were not sent to. Read from the code (no real run was available), three causes:
- The sweep read rows without waiting for names. A row draws its last message before its name, so a chat without a profile link had an empty or wrong key, did not match, and was scrolled past after one look.
- A chat that failed was dropped from the list before it was tried, so a single slow page lost it for the day.
- Each scroll step was four fifths of a screen, so a row was on screen for little more than one read.

## Approach (and alternatives rejected)
- `wanted_on_screen` reads with `scan._read_settled`, the wait Connect uses; a page whose names never load is waited for once.
- A chat that fails once is tried again on a later pass; a second failure is reported failed. `MAX_PASSES` is 3. Failed-once chats left when the run ends early (Stop, 5 failures in a row) are reported failed.
- The scroll step is half the visible list (minimum 100 px).
- Helper version 10, so Check helper offers the update.
- Not changed: same-name chats without a link are numbered (`name#2`) from the rows on screen only, while Connect numbered them across the whole list; they can still be matched wrongly. Needs the real page to design properly.

## Files touched
`laptop/sender.py`, `laptop/test_sender.py`, `laptop/helper.py` (version), docs.

## Verification (commands run + results)
- `DEBUG=1 uv run --group laptop python manage.py test laptop inbox streaks`: 360 OK. The new tests (late name, retry once, fail twice, half-screen step) fail without the change and pass with it. ruff check and format clean.
- Not verified: the real TikTok page. Whether the missed chats were these causes is a reading of the code, not a measurement.

## Follow-ups
- Update the helper from Settings, run Send now, and check the Streaks send log for any chat still failed.
