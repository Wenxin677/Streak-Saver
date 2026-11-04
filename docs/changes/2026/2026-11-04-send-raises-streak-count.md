# A good send raises the streak count by one
- Date: 2026-11-04
- Type: feat
- Related: [one Send now button](2026-11-04-one-send-now-button.md)

## Problem
The streak number on each chat was typed in once and never moved, so after each Send now the owner had to edit it by hand.

## Approach (and alternatives rejected)
`streaks.services.record_laptop_sends` adds 1 to `Conversation.streak_days` for the first good send (sent or emoji) of a chat on a local day. Pressing Send now again the same day, or a failed try followed by a success, counts once (a good `Send` row for that chat and day already exists). Failed sends and chats with no streak are left alone; the count stops at 9999 (the picker's limit). The `Send` log keeps the number the chat had when sent. The page already refreshes after the sends are recorded, so the new number shows at once. A later read of TikTok keeps it (picked streaks are `streak_manual`). Rejected: raising it on every press (a streak is one per day, so a second press would overcount).

## Files touched
`streaks/services.py`, `streaks/tests/test_streak_count.py`, docs.

## Verification (commands run + results)
- ruff clean; `streaks` and import tests: 69 OK (new: 11 tests for the count, once per day, failures, the top number, a later read).
- Not verified: the button in a browser with the laptop helper.

## Follow-ups
- A day with no send does not lower the count; TikTok ends a streak after a missed day but the app does not model that (the owner can edit the number in the picker).
