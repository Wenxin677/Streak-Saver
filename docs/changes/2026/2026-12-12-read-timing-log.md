# Read timing log
- Date: 2026-12-12
- Type: feat
- Related: ADR-0013, plans/chat-read-speed/T01-timing-log.md

## Problem
The chat read has no timing, so a speed change cannot be measured.

## Approach (and alternatives rejected)
- `scan.py` records `launch_ms`, `load_ms`, `names_ms`, `scroll_ms`, `end_ms`, `total_ms` in `LAST_STATS["times"]`; the helper returns them in `GET /scan` `stats.times` after `clean_times` (version 28 to 29).
- Settings shows "Last read: launch, page, names, scroll, end of list, save, total" in seconds. The save time is measured by the page around `POST /inbox/import/` and kept in `localStorage` `nyroReadSave`.
- No wait, stop rule or read order changes.
- Rejected: a new endpoint, server-side storage (see ADR-0013).

## Files touched
- `laptop/scan.py`, `laptop/helper.py`
- `templates/inbox/connection.html`, `assets/js/laptop.js`, `assets/js/autoread.js`
- Tests: `laptop/test_scan.py`, `laptop/test_helper_scan.py`, `inbox/tests/test_read_times.py`, `inbox/tests/test_autoread_progress.py`
- Docs: ADR-0013, `docs/architecture/components/laptop-bot.md`, `docs/testing/strategy.md`, `docs/INDEX.md`

## Verification (commands run + results)
- Tests added cover: the three read times exist and are ints; the end time covers the quiet rounds; `_scan_once` adds launch, load and total; `GET /scan` passes times and drops bad values; the helper version; the Settings line, the save time from this browser, no line for an old helper, no HTML from values; the save time is stored after an auto-read import.
- `ruff check`, `ruff format --check` and `makemigrations --check --dry-run` clean. `laptop` tests: 310 pass. Full suite: 789 of 790 pass; the one error was a timeout in the unrelated `test_preload_tabs` browser test while the machine was busy, and it passes when run alone (with the new browser tests, 33 pass, none skipped).
- Unverified against the real site: no real read has been timed.

## Follow-ups
- Read the line on the first real Connect and note the numbers before the next speed task.
