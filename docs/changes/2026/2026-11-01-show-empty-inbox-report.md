# Show what the page held when a check finds no chats
- Date: 2026-11-01
- Type: fix
- Related: docs/changes/2026/2026-11-01-shadow-dom-rows.md

## Problem
After three selector fixes, Test connection still says "found 0 chats". The diagnostics so far only went to the Render log, which the owner could not get to us, so every fix was a guess.

## Approach (and alternatives rejected)
- A check that reads no chat is now an error, not a silent 0. Its message is shown on the Settings card and the Streaks page: the row count, the deployed commit (`RENDER_GIT_COMMIT`, short), the page title, and the labels found (the first row's `data-e2e` names and classes, or the page's `data-e2e` names when no row matched). No chat text. Capped at 300 characters, as `last_error` is.
- The commit shows whether the latest deploy is live.
- Trade-off: a TikTok account with truly no chats now shows this error instead of "0 chats". Accepted; such an account has nothing to keep alive.

## Files touched
- `inbox/adapters/browser.py`, `inbox/tests/test_browser_page.py`

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test`: 203 tests, OK (the unreadable-row test now expects the error and its labels; 1 new: a page with no rows shows its labels and no text).
- `uv run ruff check .`, `uv run ruff format --check .`: pass.
- Not verified: the live site.
