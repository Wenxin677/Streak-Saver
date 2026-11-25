# Read now button on the dashboard
- Date: 2026-11-18
- Type: feat
- Related: [read progress](2026-11-18-read-progress-renames-not-found-own-name.md), [inbox](../../architecture/components/inbox.md)

## Problem
- Nyro reads the chats by itself every 30 minutes, but the owner could not ask for a read from the dashboard; the only manual way was Read chats on Settings.

## Approach
- A **Read now** button sits beside Send now and See your streaks on a linked dashboard. It calls `window.nyroReadNow()`, so it ignores the 30 minute clock and the Settings switch, and shows the existing progress bar.
- The button is disabled while a read is going. If no read can start (Nyro not running, or a read already in progress elsewhere), an error toast says so.
- The click listener is on `document`, so it survives the page-body swaps.

## Files touched
- `templates/streaks/dashboard.html`: the button.
- `assets/js/autoread.js`: click handler; the button is disabled while reading.
- Tests: `streaks/tests/test_views.py`, `inbox/tests/test_autoread_progress.py`.

## Verification
- Ruff check and format: clean.
- `manage.py test inbox.tests.test_autoread_progress streaks.tests.test_views`: 60 OK (button driven in Chromium against a fake helper).

## Not verified
- A real read through Nyro and TikTok; the look of the button on a real screen.
