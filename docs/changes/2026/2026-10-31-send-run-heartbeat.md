# Send now run heartbeat
- Date: 2026-10-31
- Type: fix
- Related: docs/changes/2026/2026-10-31-send-now.md

## Problem
`streaks/runs.py` marked any run still "running" after `STALE_AFTER` (10 min) as failed. Each chat costs a page load (up to 20 s) plus a 4-9 s pause, so an owner with about 30 or more streak chats saw "The send stopped before it finished" while the thread was still sending. The thread's `_finish` then did nothing because the row was no longer running.

## Approach (and alternatives rejected)
- The run beats into the shared Django cache (a database table, seen by every process): key `send-run-beat:<run id>`, value `timezone.now().timestamp()`, timeout `3 * STALE_AFTER`.
- A run is stale when it started more than `STALE_AFTER` ago and its last beat (none counts as stale) is more than `STALE_AFTER` old. A run older than `MAX_RUN` (30 min, `services.RUN_LOCK_SECONDS`, when the per-account lock expires) is stale whatever its beats.
- Beats happen at the start of `execute` and before every pause between sends, by wrapping the `pause` passed to `services.send_today`. `services.py` is unchanged.
- The beat key is deleted when the run finishes or is marked failed.
- Rejected: a model field (needs a migration).

## Files touched
- `streaks/runs.py` (`expire_stale`, `execute`, `_finish`, new `beat`, `_last_beat`, `BEAT_KEY`, `MAX_RUN`)
- `streaks/tests/test_send_run_heartbeat.py` (new)

## Verification (commands run + results)
- `uv run ruff check .` and `uv run ruff format --check .`: pass.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: 113 tests, OK.

## Follow-ups
None.

## Docs to update after merge
- `docs/architecture/**`: Send now runs record a liveness beat in the cache (`send-run-beat:<run id>`); a run is failed after 10 min without a beat or after 30 min in total.
- `docs/backlog.md`: close the item about long Send now runs being reported as failed, if listed.
- `docs/security/**`, `README.md`, `.env.example`: no changes (no new env vars, no new threat).
