# Pause button removed from the Streaks list
- Date: 2026-11-04
- Type: feat
- Related: none

## Problem
Every streak row on the Streaks page carried a Pause / Resume button the owner does not use.

## Approach (and alternatives rejected)
The form is removed from `templates/inbox/inbox.html`. The `toggle_pause` view, its URL and the `send_paused` field stay, so the dashboard's Paused count and the "Paused" label on a row that was already paused keep working. Rejected: deleting the view, URL and field (a larger change, and a schema change that needs a separate decision).

## Files touched
`templates/inbox/inbox.html`, `streaks/tests/test_pause.py`, docs.

## Verification (commands run + results)
- ruff clean; `streaks` and `inbox` tests: 125 OK (new: the Streaks row has no pause form; the "Paused" label test no longer expects Resume).
- Not verified: the page in a browser.

## Follow-ups
- A chat paused before this change cannot be resumed from the page. If that matters, bring the button back or clear `send_paused` in the admin.
