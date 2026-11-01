# Failed check left its lock held
- Date: 2026-11-01
- Type: fix
- Related: docs/changes/2026/2026-10-31-check-inbox-dry-run.md

## Problem
Playwright's sync API runs an event loop inside the thread that uses it. Django then refused every database and cache call made in that thread with `SynchronousOnlyOperation`. When a check failed (the live case: "TikTok signed you out"), `services._record` could not save the error and `core.limits.one_at_a_time` could not delete its lock. The lock `inbox-check:<id>` stayed for 10 minutes and every Test connection, Check inbox and Send now answered "A check or a send is already running."

## Approach (and alternatives rejected)
- `config/settings.py` sets `DJANGO_ALLOW_ASYNC_UNSAFE=true` (an existing value wins). The app is WSGI (gunicorn) with no async views, and browser work runs in its own threads, so the guard protects nothing here.
- Rejected: moving every database and cache call out of the browser's lifetime (many call sites, easy to regress); running Playwright in a separate thread per call (large change).

## Files touched
- `config/settings.py`
- `inbox/tests/test_check_with_browser_open.py` (new; real Chromium, skipped without one; fails without the fix)

## Verification (commands run + results)
- New test fails without the setting (`SynchronousOnlyOperation`) and passes with it.
- `DEBUG=1 uv run python manage.py test`: 194 tests, OK.
- `uv run ruff check .` and `uv run ruff format --check .`: pass.
- Not verified: the live Render service (needs a deploy). Whether TikTok really signed the owner out is separate; reconnect on Settings if the next check says so.

## Follow-ups
- A crash still leaves a lock for up to 10 to 30 minutes (no way to clear it). See `docs/backlog.md`.

## Docs to update after merge
- `docs/architecture/**`, `docs/security/**`, `README.md`, `.env.example`: no changes.
