# Stop button, Quit helper, and double-click launchers
- Date: 2026-11-04
- Type: feat
- Related: ADR-0005, docs/architecture/components/laptop-bot.md, docs/security/threat-model.md (T16)

## Problem
Starting the helper still needed a terminal command, a running bot could only be ended by shoving the mouse into a screen corner, and the helper could only be closed from its window.

## Approach (and alternatives rejected)
- `streak_bot.Bot` takes an optional `should_stop` callable, checked at the start, each loop, before each chat click and before the sticker click. A stop raises a private `Stopped`, which sets `Result.problem` and closes the tab only if the bot opened one.
- `helper.py`: `POST /stop` (sets a flag; 200 when nothing runs) and `POST /quit` (sets the flag, answers, then a thread waits for the run to end and calls `server.shutdown()`). Same token/origin/host checks as every route. `run_bot` is now `run_bot(dry_run, should_stop)`.
- The helper remembers `--site` in `<config dir>/streak-saver/helper-site` and asks for it on first start, so `laptop/start-helper.command` and `laptop/start-helper.bat` need no arguments.
- Settings page: Stop (enabled only while a run is active) and Quit helper (asks to confirm).
- Rejected: killing the bot thread (not possible safely in Python); a launcher that embeds the site address (it would be stale on a different deployment).

## Plan simulations
Stop with nothing running (200, "Nothing is running"); stop during the start delay (no tab opened, none closed); stop mid-send (no sticker click after the check); quit during a run (flag set, helper waits up to 20 s then exits); quit then page action (page says it cannot reach the helper); forged stop/quit (403); GET on /stop (405); uv missing (launcher says so and pauses).

## Files touched
`laptop/streak_bot.py`, `laptop/helper.py`, `laptop/start-helper.command`, `laptop/start-helper.bat`, tests for both, `assets/js/laptop.js`, `templates/inbox/connection.html`, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test`: 308 tests, OK. `uv run ruff check .` and `ruff format --check .`: clean.
- Real-socket smoke test (not committed): `POST /quit` answered 202 and the server thread ended.
- Not verified: the launchers on a real Mac or Windows machine, the real screen and TikTok, Stop during a real run.

## Follow-ups
- Run both launchers and Stop on the real laptop. The `.command` file needs its executable bit (set in git); if a download strips it, run `chmod +x laptop/start-helper.command` once.
