# TikTok signs the connection out right after connecting
- Date: 2026-11-01
- Type: fix
- Related: docs/decisions/ADR-0004-paste-cookie-connect.md

## Problem
Seconds after connecting, Test connection said "TikTok signed you out." This is the risk ADR-0004 left unverified: a session rebuilt from `sessionid` alone is refused. The page told the owner to copy only `sessionid`, and headless Chromium sends a `HeadlessChrome` user agent.

## Approach (and alternatives rejected)
- `inbox/adapters/browser.py`: the browser context sends a plain Chrome user agent built from the real build (`user_agent()`).
- `templates/inbox/connection.html`: the first choice is now the whole `Cookie` request header, with `sessionid` alone as the last resort.
- Rejected: spoofing more of the browser (fingerprint, webdriver flags); not needed to name the browser plainly and a larger change.

## Files touched
- `inbox/adapters/browser.py`, `templates/inbox/connection.html`
- `inbox/tests/test_user_agent.py` (new)

## Verification (commands run + results)
- See the commit; run `DEBUG=1 uv run python manage.py test inbox` and `uv run ruff check .`.
- Not verified: the live TikTok. No account here, so whether this stops the sign-outs is untested.

## Follow-ups
- If it still signs out, TikTok may also tie the session to the IP address (Render is a datacenter). Then use `manage.py tiktok_login` on your own computer and upload the file, or run the check from a home connection.

## Docs to update after merge
- `docs/architecture/components/inbox.md`: "Unverified" paragraph, once the live result is known.
