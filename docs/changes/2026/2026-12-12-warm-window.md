# Warm TikTok window
- Date: 2026-12-12
- Type: feat
- Related: ADR-0017, ADR-0015, plans/chat-read-speed/T05-warm-window.md

## Problem
Every read and every send launched a new TikTok browser window and waited for the Messages page before it did any work.

## Approach (and alternatives rejected)
- The helper keeps one hidden window open for the active account (`laptop/warm.py`: `WarmWindow`, `WarmPool`). Each window has its own owner thread that runs Playwright and the jobs handed to it.
- The site sends a heartbeat (`POST /warm`) every 30 s while it is visible and focused (`assets/js/warm.js`). The helper closes the window 600 s after the last one and reloads a page loaded over 900 s ago, never during a job.
- `POST /warm/close` closes one or all windows; `GET /status` adds `can_warm` and `warm`; Quit and Update close windows first.
- Reads started in the background and sends use the window (`scan.read_page`, `sender.send_on_page`, extracted from `_scan_once` and `send_chats`); any failure falls back to the cold launch. Connect closes the window and launches as before.
- Settings has a switch, "Keep TikTok ready while this site is open", on by default (`localStorage` `nyroWarm`).
- `HELPER_VERSION` is 32.
- Rejected: the idle clock in the page, a freeze or minimise step, using Playwright from the request thread.

## Files touched
- `laptop/warm.py` (new), `laptop/helper.py` (`_warm`, `_scan_work`, `_work_handles`, `_quit`, `_update`, `_status`, `main`, `HELPER_VERSION`), `laptop/scan.py` (`read_page`), `laptop/sender.py` (`send_on_page`)
- `assets/js/warm.js` (new), `assets/js/settings.js`, `templates/base.html`, `templates/inbox/connection.html` (`#warm-toggle`), `inbox/laptop_install.py` (`BUNDLE_FILES`)
- Tests: `laptop/test_warm.py` (new), `laptop/test_helper_scan.py` (`WarmTests`), `laptop/test_sender.py`, `inbox/tests/test_warm_beat.py` (new), `inbox/tests/test_laptop_install.py`
- Docs: ADR-0017, `docs/architecture/components/laptop-bot.md`, `docs/security/threat-model.md` (T16), `docs/testing/strategy.md`, `docs/INDEX.md`, the plan README and T05 status

## Verification (commands run + results)
- Tests added: see the files above. The docs writer ran no commands; the build and test results belong to the PR.
- Unverified against the real site and real laptops: window flags, Page Visibility and focus behaviour, TikTok keeping a long-open Messages page live.
- Unverified against the real site: how a hidden window behaves on real Windows and macOS (it may appear or take focus).
- A cold run and a warm window never share a profile folder (lock rules in ADR-0017); `test_a_run_that_starts_after_the_busy_check_still_finds_the_window` covers the case of a run starting just after the pool's busy check.

## Follow-ups
- T06 (power-aware), T07 (more windows), T08 (quick reads in the window).
