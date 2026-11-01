# Report what TikTok served when the inbox doesn't load
- Date: 2026-11-01
- Type: fix
- Related: docs/architecture/components/inbox.md, docs/changes/2026/2026-11-01-live-chat-selectors.md

## Problem
After the live-selector fix, the Streaks page still said "The TikTok inbox didn't load" with zero chats. The app could not tell why: a slow page, a captcha, or different selectors all look the same.

## Approach (and alternatives rejected)
- `PAGE_WAIT_MS` 20 s to 45 s: a free Render instance has a fraction of a CPU, and TikTok's Messages page is heavy.
- When the chat list never appears, the page is inspected and one log line is written: path, title, whether a captcha shows, and the `data-e2e` names on the page. No chat text is logged.
- A captcha now gets its own error message.
- Rejected: logging or saving the page HTML on the server; it holds chat names and messages.

## Files touched
- `inbox/adapters/browser.py`, `inbox/adapters/selectors.py`, `inbox/tests/test_browser_reuse.py`

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox`: 96 tests, OK (2 new: the log line has the `data-e2e` names and not the text; a captcha page gives the captcha error).
- `uv run ruff check .` and `uv run ruff format --check .`: pass.
- Not verified: the live site. The next failed check on Render writes the "Inbox didn't load:" line; its `data-e2e` list shows the real chat-row name.
