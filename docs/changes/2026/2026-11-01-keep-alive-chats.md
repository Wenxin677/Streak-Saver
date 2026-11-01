# Owner picks the chats to keep alive
- Date: 2026-11-01
- Type: change
- Related: docs/changes/2026/2026-10-31-stale-streaks.md

## Problem
After connecting, Test connection said "found 0 chats, 0 with a streak". The owner confirmed tiktok.com's web inbox shows no streak, so detecting streaks from the page cannot work. The 0 chats part is separate: the chat-row selectors are unverified guesses (see `inbox.md`), and a check where rows matched but none could be read was reported as a green success.

## Approach (and alternatives rejected)
- New `Conversation.keep_alive` (default off, migration `inbox/0003`). The daily send (`streaks.services.pending`) and the Send now report go to ticked chats only; the pause flag still applies on top.
- `streaks:toggle_keep` (POST, owner's chats only, fixed redirect) and a Keep alive / Stop button on every row of the Streaks page; tabs are now Keeping alive / Other chats; the dashboard counts ticked chats.
- `BrowserConnector.inbox()` raises "Found chat rows but couldn't read any" when rows exist and none yields a key.
- Rejected: reading streak text inside each open chat (slow, and what the web shows for an ordinary streak is unseen); inverting `send_paused` (silently changes what stored data means).

## Files touched
- `inbox/models.py`, `inbox/migrations/0003_conversation_keep_alive.py`, `inbox/views.py`, `inbox/adapters/browser.py`
- `streaks/services.py`, `streaks/runs.py`, `streaks/views.py`, `streaks/urls.py`
- `templates/inbox/inbox.html`, `templates/streaks/dashboard.html`, `_send_panel.html`, `schedule.html`
- Tests: `streaks/tests/test_keep_alive.py` (new); updated `inbox/tests/helpers.py` (`keep_streaks`) and the send tests that assumed a streak meant a send; `test_stale_streaks` home test now asserts a ticked chat stays listed; new unreadable-rows test in `inbox/tests/test_browser_page.py`.

## Verification (commands run + results)
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all but one test passed on the first run; that one was rewritten for the new rule, then `test inbox streaks.tests.test_keep_alive` (104 tests) OK. A final full run was not repeated after that edit.
- `uv run ruff check .`, `ruff format --check .`, `makemigrations --check --dry-run`: pass.
- Not verified: anything against the real TikTok. The "0 chats" cause is still unknown; it needs the real chat-row HTML to fix `selectors.py`.

## Follow-ups
- Fix `selectors.py` from a real chat row (owner to supply the row's outerHTML). Until then no chat is listed, so none can be ticked.
- The profile card still counts chats by `streak_days`.

## Docs to update after merge
- `docs/architecture/**`, `README.md`: done in this change. `docs/security/**`, `.env.example`: no changes.
