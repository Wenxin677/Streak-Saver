# Read chat rows through Playwright, not document.querySelectorAll
- Date: 2026-11-01
- Type: fix
- Related: docs/changes/2026/2026-11-01-read-rows-without-labels.md

## Problem
Still "found 0 chats", with no error. The chat rows were found by Playwright's wait, but the page script read them with `document.querySelectorAll`, which does not reach into shadow DOM. Playwright's lookup does. Rows inside shadow DOM were seen by the wait and missed by the read, so the read returned nothing and no warning was logged.

## Approach (and alternatives rejected)
- Rows are found with `page.locator(CHAT_ROW)` and read with `evaluate_all`; the text wait, the scroll and the row report use locators too.
- The page report walks open shadow roots for `data-e2e` names.
- Every inbox read logs `Inbox read: N rows, M chats.`
- Shadow DOM on the live page is a hypothesis that fits the symptom, not confirmed; the new log line shows which case it is.

## Files touched
- `inbox/adapters/browser.py`, `inbox/tests/test_browser_page.py`

## Verification (commands run + results)
- Scratch check: a row inside an open shadow root gives `document.querySelectorAll` 0, `locator.evaluate_all` 1.
- `DEBUG=1 uv run python manage.py test`: 202 tests, OK (1 new: a chat inside shadow DOM is read).
- `uv run ruff check .`, `uv run ruff format --check .`: pass.
- Not verified: the live site.
