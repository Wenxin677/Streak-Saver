# Read chat rows when TikTok's name label is unknown
- Date: 2026-11-01
- Type: fix
- Related: docs/changes/2026/2026-11-01-inbox-load-report.md

## Problem
Test connection said "Connected: found 0 chats". The chat rows were found (the wait passed), but every row was dropped: no name, no @name and no profile link matched, so each row had no key.

## Approach (and alternatives rejected)
- Before reading, wait until a row has text: TikTok can show empty placeholder rows first.
- When the name selector matches nothing, the name is the row's first text that is not the last message, a time (starts with a digit), or the streak badge.
- When rows are found but none can be read, one log line lists the first row's `data-e2e` names and classes (no text), so the selectors can be fixed from the Render log.
- Rejected: guessing more class names; the log line gives the real ones.

## Files touched
- `inbox/adapters/browser.py`, `inbox/tests/test_browser_page.py`

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox`: 99 tests, OK (3 new).
- `uv run ruff check .`, `uv run ruff format .`: pass, nothing to reformat.
- Not verified: the live site. A name that starts with a digit is skipped by the fallback.
