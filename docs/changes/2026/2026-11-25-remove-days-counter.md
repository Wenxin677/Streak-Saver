# Remove the days counter from chats
- Date: 2026-11-25
- Type: change
- Related: [edit streak days](2026-11-04-edit-streak-days.md)

## Problem
Chats showed and asked for a number of streak days. The owner only wants a chat to have a streak or not.

## Approach (and alternatives rejected)
The days box is gone from the picker tile, the number is gone from the chat list, the dashboard (Next up, Top streaks, rename card) and the profile, and the list's Edit button, its `POST /inbox/streak/<pk>/days/` route and `services.set_streak_days` are removed. A ticked chat with no number still starts at 1 (`services.save_streaks`). The `streak_days` column stays: it is the on/off flag (greater than 0) and still rises on the first send of the day, and Nyro's levels still use it. Rejected: dropping the column (schema change, not asked for).

## Files touched
`templates/inbox/_picker.html`, `inbox.html`, `_profile.html`, `templates/streaks/dashboard.html`, `inbox/views.py`, `urls.py`, `services.py`, `assets/css/app.css`, tests, docs.

## Verification (commands run + results)
- ruff check and format clean; `inbox` and `streaks` tests ran; the one failure (the picker test that expected the days input) was updated, the rest pass.
- Not verified: the page in a browser.

## Follow-ups
- Nyro's caption and levels on the dashboard still count days.
