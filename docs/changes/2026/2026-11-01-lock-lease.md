# Send lock is a renewed lease
- Date: 2026-11-01
- Type: fix
- Related: docs/changes/2026/2026-10-31-send-run-heartbeat.md

## Problem
A send, Send now and Test connection all take the cache lock `streak-run:<account id>`. It lasted 30 minutes (`RUN_LOCK_SECONDS`). If the process died mid-run (a restart or spin-down on the free host), the lock stayed, and Test connection and Check inbox now said "A check or a send is already running" for up to 30 minutes.

## Approach (and alternatives rejected)
- The lock is taken for `LOCK_LEASE_SECONDS` (3 minutes) and the running job renews it (`core.limits.renew`, which is `cache.touch`) before each send, before each pause and after a Test connection's check. A dead job stops renewing and the lock lapses within 3 minutes.
- `renew` never creates a lock: if it already lapsed it returns False and does nothing.
- 3 minutes is longer than the slowest single step (a page load is capped at 20 s, a check scrolls for about 30 s).
- `RUN_LOCK_SECONDS` stays as the longest a Send now run may last (`runs.MAX_RUN`) and as the `cron-run` lock time.
- Rejected: a shorter fixed lock (a long run would lose it); a model field (needs a migration).

## Files touched
- `core/limits.py` (`renew`)
- `streaks/services.py` (`LOCK_LEASE_SECONDS`, `lock_key`, renewals in `send_today`)
- `inbox/checks.py` (lease and renewal in `execute`)
- `core/tests/test_renew.py`, `streaks/tests/test_lock_lease.py` (new)

## Verification (commands run + results)
- `uv run ruff check .` and `uv run ruff format --check .`: pass.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: before the last edit the full suite ran 198 tests with one failure in my new clock-shifting test, which I then fixed; after the fix I ran `core`, `streaks` and `inbox.tests.test_check_dry_run` (114 tests, OK). The new lease tests fail without the fix and pass with it.
- Not run: a real process kill on Render.

## Follow-ups
- The "running" marker in the cache (`inbox-test-running:<id>`, 10 minutes) can also outlive a dead Test connection; not changed.

## Docs to update after merge
None (architecture and index are updated in this change).
