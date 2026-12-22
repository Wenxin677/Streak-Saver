# Dashboard: button clean-up
- Date: 2026-12-19
- Type: change

## Problem
The dashboard had too many buttons of the same weight: three large buttons in the footer, a long "Send all to" legend and help paragraph in the Both accounts box, and a Background box with a paragraph and a button.

## Approach (and alternatives rejected)
- Footer: Send now (split) and Read now stay. "See your streaks" is no longer a button; it is a text link at the end of the sentence under the title (the Streaks tab is already in the bar).
- Both accounts: the legend reads "Send to", the account chips stay on one row (they wrap again at 560 px), Send all is filled and Read all outlined, and the buttons sit in an equal 2 column grid (3 columns while Resume shows, picked with `:has`). The long help paragraph is one muted line: "Read all reads every account, ticked or not." (`#run-all-help` and `aria-describedby` kept.)
- Send all becomes "Stop all" while a list runs; `run-all.js` now also drops the filled look for it (`line` class toggled), so Stop all is not the same as the idle button. No other change to `run-all.js`.
- Background: a slim row with a status dot and short text ("Hidden TikTok window ready" / "Background activity stopped") and the button on the right. `bg-stop.js` toggles an `off` class on the row for the dot colour.
- Rejected: changing the stand-in pages of the browser tests (they have their own markup).

## Files touched
- `templates/streaks/dashboard.html`, `assets/css/app.css`, `assets/js/bg-stop.js`, `assets/js/run-all.js`, `inbox/tests/test_accounts_a11y.py`, `inbox/tests/test_bg_stop.py`, `docs/architecture/components/streaks.md`, `docs/decisions/ADR-0018-send-and-read-all-accounts-from-the-page.md`, `docs/INDEX.md`.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox streaks`: 629 tests, OK, none skipped (real Chromium).
- `uv run ruff check` and `ruff format --check` on `inbox/tests` and `streaks/tests`: clean.
- Dashboard rendered by a dev server on a throwaway sqlite database with two linked accounts, screenshots at 1280 and 390 px (dark and light). Not seen with a real helper, a paused list (3 column grid) or a running list (Stop all look).
