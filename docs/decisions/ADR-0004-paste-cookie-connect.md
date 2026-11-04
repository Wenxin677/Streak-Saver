# ADR-0004: Connect TikTok by pasting the login cookie
- Status: superseded by ADR-0010
- Date: 2026-10-31

## Context
The owner had to run `manage.py tiktok_login` on their own computer and upload `tiktok-session.json`. They want connecting to feel like the connected-accounts area of the Computer Science A project: a card per platform, a Connect button, a guided flow, messages, Disconnect.

That project connects accounts through a hosted OAuth service. TikTok's official login and APIs cannot read direct messages or streaks ([ADR-0001](ADR-0001-tiktok-via-browser.md)), so an OAuth flow would connect an account that the app still could not use.

## Decision
The Settings page gets a Connected account card and a guided in-site step: the owner signs in at tiktok.com in their own browser, copies the `sessionid` cookie (or the whole cookie header) and pastes it into a password-type box. A pure parser (`inbox/cookies.py`) builds the Playwright storage state, and the existing `services.connect` validates, encrypts and stores it. The saved-session upload stays as an "Advanced" fallback. A **Test connection** button runs `services.check` in a background thread (as Send now does) and shows the result or the user-safe error.

Scope: one account per user, no new table (the check result is read from the account), no new dependency, no external image or script.

## Alternatives considered
- **OAuth / a hosted connector (as in the Computer Science A project):** rejected. It has no inbox or streak access, and the app would still need a browser session.
- **Remote browser (the owner signs in to TikTok inside a streamed browser on the server):** rejected for now. Chromium for a long interactive session does not fit the free 512 MB host, and the owner would type their TikTok password into a page the server relays. Kept in the backlog.
- **Browser extension that exports the cookie:** rejected: a new thing to build, install and trust.
- **Keep only the file upload:** rejected: needs a local Python setup and a terminal.

## Consequences
- Good: no local tooling needed; one page to connect, test, replace and disconnect; the credential never leaves the owner's hands except into an encrypted column.
- Bad, unverified: a session rebuilt from `sessionid` alone may be refused by TikTok if it also checks other cookies or the browser fingerprint. Sending can then fail; the fallback remains. No real TikTok account was available to test.
- Bad: a pasted cookie is a password-equivalent that users can be tricked into pasting elsewhere; see threat T10 in the [threat model](../security/threat-model.md).
