# Nyro without days, and a Read chats button on the Streaks tab
- Date: 2026-11-25
- Type: change
- Related: [remove days counter](2026-11-25-remove-days-counter.md)

## Problem
Nyro's caption and level line still showed days. Re-reading chats meant going to Settings.

## Approach (and alternatives rejected)
The "N days old" caption and the "N days to next level" text are gone; Nyro keeps its level name. The Streaks tab has a Read chats button under Send now, with the same progress bar as the dashboard (the existing `data-read-now` handler), replacing the Tips link to Settings. Rejected: new JavaScript, since the dashboard's handler already works on any page.

## Files touched
`templates/streaks/dashboard.html`, `templates/inbox/inbox.html`, `assets/css/app.css`, `inbox/views.py`, `streaks/views.py`, `inbox/tests/test_manual_streaks.py`, docs.

## Verification (commands run + results)
- ruff check and format clean; `inbox` and `streaks` tests: 344 OK, plus 1 new test for the button.
- Not verified: pressing Read chats with the laptop helper running, and the look of the page in a browser.

## Follow-ups
- Nyro's levels still depend on the best streak in days, only hidden.
