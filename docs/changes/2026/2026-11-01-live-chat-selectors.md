# Use TikTok's real chat list selectors
- Date: 2026-11-01
- Type: fix
- Related: docs/architecture/components/inbox.md

## Problem
With a session uploaded from `tiktok_login`, Test connection said "The TikTok inbox didn't load." The session was accepted (no login redirect), but the guessed selector `chat-list-item` matches nothing on the live Messages page.

## Approach (and alternatives rejected)
- A probe of the live page listed its `data-e2e` values: the chat list is `dm-new-conversation-list`, a row is `dm-new-conversation-item`, the name is `dm-new-conversation-nickname`.
- `inbox/adapters/selectors.py`: those three are added first; the earlier guesses stay as alternatives so existing tests and fake pages still apply.
- Not changed: handle, preview, message box, sticker and message selectors. The probe did not open a chat, so their live names are still unknown.
- Rejected: rewriting the test fixtures to the new names; the union selector is smaller and weakens nothing.

## Files touched
- `inbox/adapters/selectors.py`

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox`: 94 tests, OK.
- `uv run ruff check .` and `uv run ruff format --check .`: pass.
- Not verified: the live site after deploy. Whether rows load, and whether the preview, streak badge and send selectors match, is untested.

## Follow-ups
- Run Test connection after deploy. If it passes the inbox but fails at "Found the message box" or "Found the sticker button", probe an open chat for those `data-e2e` values.

## Docs to update after merge
- `docs/architecture/components/inbox.md`: note which selectors are confirmed live, once the result is known.
