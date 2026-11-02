# Settings page leads with the laptop bot
- Date: 2026-11-02
- Type: feat
- Related: docs/architecture/components/laptop-bot.md, docs/changes/2026/2026-11-02-set-streaks-by-hand.md

## Problem
The Settings page only offered the server cookie connection, but the owner now runs the pyautogui laptop bot, which needs no server connection.

## Approach (and alternatives rejected)
- A **Laptop bot** card comes first: pull and `uv sync --group laptop`, cut the three screenshots, sign in, `--dry-run`, then the real run, plus the stop-by-corner and once-a-day notes and a link to Set streaks.
- The cookie connection is kept, but under a collapsed "Optional: connect the server with a cookie" section (open when already connected). The account card now says the connection is not needed for the laptop bot.
- Rejected: removing the cookie connection. The server check feeds the chat list for Set streaks and Send now, and its code and tests stay.

## Files touched
`templates/inbox/connection.html`, `templates/inbox/_account_card.html`, `assets/css/app.css`, `inbox/tests/test_manual_streaks.py`.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox streaks.tests.test_send_now`: OK (before the two new page tests).
- `DEBUG=1 uv run python manage.py test`: 241 tests, OK; `ruff check` and `ruff format --check` pass.
- Not verified: how the page looks in a browser.
