# Edit the streak days from the chat list
- Date: 2026-11-04
- Type: change
- Related: [picker tile grid](2026-11-04-picker-tile-grid.md)

## Problem
A wrong streak number could only be fixed by going back to the picker page.

## Approach (and alternatives rejected)
Every chat with a streak on the Streaks / All chats list has an Edit button. It opens a small native popover (no script) with the days box and Save / Cancel, and posts to the new `POST /inbox/streak/<pk>/days/` (`services.set_streak_days`). Only whole numbers 1 to 9999 are accepted; to clear a streak the existing Not a streak button is used. Another owner's chat is a 404. Rejected: inline editing of the number in the tag (needs script and is easy to trigger by accident).

## Files touched
`inbox/services.py`, `inbox/views.py`, `inbox/urls.py`, `templates/inbox/inbox.html`, `assets/css/app.css`, `inbox/tests/test_remove_new.py`, docs.

## Verification (commands run + results)
- ruff check and format clean; `inbox` and `streaks` tests: 185 OK (4 new).
- In headless Chromium: Edit on a 12 day chat, typed 15, Save; the list showed 15 and a confirmation.
- Not verified: older browsers without the popover attribute (the Edit button then does nothing; the picker page still works), light theme.

## Follow-ups
- None.
