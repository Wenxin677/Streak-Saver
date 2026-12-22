# Dashboard: minimal, week first
- Date: 2026-12-20
- Type: change

## Problem
The right column of the dashboard stacked three chat lists (Next up, Top streaks, a Nyro level box) under the weekly tracker. They repeated what the Streaks tab and the Nyro stage already show.

## Approach (and alternatives rejected)
- Removed the "Next up" card, the "Top streaks" list and the "Nyro" level box. The Nyro level stays in the stage header.
- The Today box with the weekly tracker is now the first box in the column, above Accounts, Both accounts and Background.
- Kept the action prompts (Same person?, Chat not found, New chats): they ask a question and are not lists. The "Same person?" card no longer has "Next up" as its fallback.
- Removed the `next_up` and `top_chats` context values and the CSS only they used (`.row*`, `.next-card`, `.next-text/-name/-state`, `.top`, `.nyro-line`).
- Rejected: hiding the lists with CSS only (dead markup and queries stay).

## Files touched
- `templates/streaks/dashboard.html`, `streaks/views.py`, `assets/css/app.css`, `streaks/tests/test_views.py`, `inbox/tests/test_manual_streaks.py`, `docs/INDEX.md`.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test streaks.tests.test_views inbox.tests.test_manual_streaks`: 83 tests, OK. Full `streaks inbox` run before the test fixes: 627 tests, 3 problems, all in tests that asserted the removed lists; fixed and re-run.
- `uv run ruff check` and `ruff format --check` on `streaks` and `inbox/tests`: clean.
- Dashboard rendered from seeded data in Chromium at 1280 px (light, dark). Not checked at phone width.
