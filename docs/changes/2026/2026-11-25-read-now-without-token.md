# Read now says when this browser is not connected
- Date: 2026-11-25
- Type: fix
- Related: [read now button](2026-11-18-read-now-button.md), [inbox](../../architecture/components/inbox.md)

## Problem
- Pressing **Read now** did nothing, with no message, in a browser that had no saved Nyro token (never paired, another site address, or site data cleared). `assets/js/autoread.js` stopped before it registered the click handler.

## Approach
- When there is no token, a click on Read now shows an error toast, "This browser is not connected to Nyro yet. Open Settings and press Connect.", with an Open Settings link. Nothing else changes for a paired browser.

## Files touched
- `assets/js/autoread.js`: click handler for the no-token case.
- Test: `inbox/tests/test_autoread_progress.py`.

## Verification
- Ruff check and format: clean.
- `DEBUG=1 manage.py test inbox.tests.test_autoread_progress inbox.tests.test_helper_update_notice streaks.tests.test_views`: 69 OK (the new test drives Chromium with no saved token and checks the toast and its Settings link). Run on Python 3.13; the project asks for 3.14.

## Not verified
- A real unpaired browser on the live site.
