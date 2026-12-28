# A send log posted twice is saved once
- Date: 2026-12-28
- Type: fix
- Related: ADR-0020

## Problem
The page posts the send log again on a network error, a 5xx or no answer. If the first post had been saved and only its answer was lost, the sends were logged twice, and a failed chat's extra rows could raise a false "Couldn't send 3 times today" alert.

## Approach (and alternatives rejected)
- `postSends` puts a `run` id in the body, the same on every try of one log.
- `record_laptop_sends` claims the id with `cache.add` (the database cache, one hour). The claim is a row in the same database transaction as the sends, so a failed save releases it. A repeat gets the first count and writes no sends.
- A body without `run` (a page loaded before this change) is saved as before.
- Rejected: a new column on `Send` (a schema change); comparing bodies (a real second Send now can post the same lists).

## Files touched
`assets/js/send-all.js`, `inbox/views.py`, `inbox/tests/test_import.py`, `streaks/tests/test_send_log.py`.

## Verification
- Full test run, `ruff check`, `ruff format --check`: see the pull request.
- Two posts arriving at the same moment on PostgreSQL: not tested (tests run on SQLite).
