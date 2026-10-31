# Connect TikTok from the Settings page
- Date: 2026-10-31
- Type: feat
- Related: ADR-0004, ADR-0003
## Problem
Connecting TikTok needed a local terminal and a file upload, and there was no way to check the connection short of sending.
## Approach (and alternatives rejected)
Settings-style page with a Connected account card, a four-step guide (works without JavaScript), a paste box that takes the `sessionid`, a cookie header or the session JSON, and a Test connection button run as a background job. Alternatives (OAuth, remote browser, extension) are in ADR-0004. No database change: the check result is read from the account and a cache marker says "running".
## Files touched
- `inbox/cookies.py` (new, pure parser), `inbox/checks.py` (new, background check), `inbox/services.py` (`session_hint`, `BUSY`), `inbox/forms.py` (`PasteForm`), `inbox/views.py`, `inbox/urls.py`, `inbox/models.py` (`needs_reconnect` property).
- `templates/inbox/connection.html`, `templates/inbox/_account_card.html`, `assets/css/app.css` (new `.cookie-steps`, `.chip`, `.acct-*`), nav label "Settings" (`accounts/context_processors.py`).
- Tests: `inbox/tests/test_cookies.py`, `inbox/tests/test_connect_view.py`.
- Docs: inbox.md, deployment.md, README, ADR-0004, threat model (T10), backlog, INDEX.
## Verification (commands run + results)
- `uv run python manage.py test`: all pass (106 tests at the time of writing).
- `uv run ruff check . && uv run ruff format --check .`: clean.
- Ran the app with `TIKTOK_ADAPTER=fake` and walked it in Chromium with Playwright: not connected, bad paste (box emptied, inline error), paste, Connected with `sessionid ending …a1b2`, Checking with spinner, "Connected: found 3 chats, 2 with a streak", Disconnect, and a phone-width view.
- **Not verified:** that the real TikTok accepts a session built from a pasted `sessionid`; the Docker build; the Render deploy (no TikTok account, no Docker daemon, Neon and Render blocked).
## Follow-ups
- First real run: if checks say "signed you out" right after connecting, fall back to `tiktok_login` and note which extra cookies TikTok needs.
- Remote-browser login (backlog).
