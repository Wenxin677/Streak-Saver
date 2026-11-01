# Log where TikTok redirects a signed-out check
- Date: 2026-11-01
- Type: fix
- Related: docs/architecture/components/inbox.md

## Problem
A freshly pasted cookie still ended in "TikTok signed you out." The cause (expired cookie, or TikTok refusing the server's headless browser) could not be told apart from the message alone.

## Approach (and alternatives rejected)
- When the Messages page lands on a login URL, log its path (query dropped, it can carry tokens) as a warning. The Render log then shows the page TikTok sent the browser to.
- Rejected: changing the user agent or hiding the automation flag to look like a normal browser; it disguises the app from TikTok's bot detection.

## Files touched
- `inbox/adapters/browser.py`

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox`: 92 tests, OK.
- `uv run ruff check .` and `uv run ruff format --check .`: pass.
- Not verified: the live Render service (needs a deploy) and any real TikTok behaviour.

## Follow-ups
- If the log shows a login page for a good cookie, connect with `manage.py tiktok_login` on the owner's computer and upload the session file.

## Docs to update after merge
- `docs/architecture/**`, `docs/security/**`, `README.md`, `.env.example`: no changes.
