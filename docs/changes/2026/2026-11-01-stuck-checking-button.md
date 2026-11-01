# Checking button stuck after a dead check
- Date: 2026-11-01
- Type: fix
- Related: docs/changes/2026/2026-11-01-async-guard-stuck-lock.md

## Problem
A check runs in a daemon thread. If the server restarts or a worker is recycled mid-check, nothing clears the "running" marker, so the Streaks page shows a disabled "Checking..." button until the marker expires (10 minutes), and the check lock blocks a retry for as long.

## Approach (and alternatives rejected)
- `inbox/checks.py`: a small heartbeat thread touches the running marker and the two locks every 15 s, shortening their expiry to 60 s. A dead process stops beating, so all three lapse within a minute. `cache.touch` only extends keys that still exist, so a finished check is not revived.
- Rejected: simply shortening the marker (a slow check would then look dead and a second one could start).

## Files touched
- `inbox/checks.py`
- `inbox/tests/test_check_heartbeat.py` (new)

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox`: OK. `uv run ruff check .`: pass.
- Not verified: the live Render service, and whether the live cause was a restart (inferred from the screenshot: checked 2 h ago, spinner not clearing).

## Follow-ups
- If the button still sticks with the service up, the check itself is hanging; look at the Render logs.

## Docs to update after merge
- `docs/architecture/**`, `docs/security/**`, `README.md`, `.env.example`: no changes.
