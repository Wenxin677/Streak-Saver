# Send now can be pressed many times a day
- Date: 2026-11-05
- Type: feat
- Related: none

## Problem
Send now left out any chat that already had a good send today (and any chat with 3 failures), so a second press did nothing.

## Approach (and alternatives rejected)
- `streaks.services.pending()` returns every streak chat that is not paused or removed. It no longer looks at today's sends, so it is one query.
- The streak rule is unchanged: `record_laptop_sends` raises `streak_days` only for a chat's first good send of the local day. Later sends the same day are logged but do not count.
- `MAX_TRIES` stays, but only decides when the failure alert fires.
- Rejected: a separate "send again" button; the one button is simpler.

## Files touched
`streaks/services.py`, `streaks/tests/test_services.py`, `streaks/tests/test_send_timezone.py`, `inbox/tests/test_views.py`, `assets/js/send-all.js`, two templates, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test`: 362 passed, 1 old test (settings page hid sent chats) failed as expected; updated it, then `inbox.tests.test_import` and `streaks` pass (70 tests).
- New test `test_the_streak_grows_only_on_the_first_good_send_of_a_day`: failure keeps 5, first good send 6, two more good sends stay 6, next day 7.
- `ruff check .` and `ruff format --check .` clean.
- Not run against a real TikTok window.
