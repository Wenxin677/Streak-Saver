# Read the whole chat list and key chats on the profile link
- Date: 2026-10-31
- Type: fix
- Related: inbox/adapters/browser.py, inbox/adapters/selectors.py

## Problem
1. `BrowserConnector.inbox()` read only the chat rows already in the page. TikTok's list very likely loads more rows as it scrolls (not verified on the live site), so streaks below the first screen were never found.
2. A chat's key (`Conversation.handle`) was the @name text, else the display name. Two contacts with the same display name and no @name were merged into one chat, and only one got the sticker.

## Approach (and alternatives rejected)
- `inbox()` and `_open_chat()` scroll the list first: up to 30 rounds, each scrolls the last row into view (and the `CHAT_LIST` box to its end), waits 800 ms, and stops when the row count did not grow for 2 rounds in a row or reached `MAX_CHATS`.
- Each row also returns `link`, the username from the first `a[href*="/@"]` in the row (else "").
- Handle priority: `"@" + link`, then the @name text, then the display name. A row with the same handle as an earlier row is dropped (first kept); the number dropped is logged at info, without names.
- `_open_chat(page, handle)` keeps its signature. It matches the link-derived "@user", the @name text or the display name; if none match it scrolls the list and tries again before raising the existing error.
- No schema change. Stored handles that were @name text stay identical when the link gives the same username. A chat that was keyed by display name may get one new row; the old one is cleaned up by the change that zeroes streaks of chats missing from a check.
- Rejected: scrolling only the `CHAT_LIST` element (its selector is a guess); scrolling the last row into view works whichever ancestor scrolls.

## Files touched
- `inbox/adapters/browser.py`: `_READ_ROWS`, `inbox()`, `_open_chat()`, new private helpers `_chat_key`, `_pause`, `_load_all_rows`, `_find_row`.
- `inbox/adapters/selectors.py`: `CHAT_LIST`, `CHAT_PROFILE_LINK`.
- `inbox/tests/test_browser_page.py`, `inbox/tests/helpers.py`: real-Chromium tests (links, fallbacks, same name, duplicates, scrolled list, `_open_chat` after scrolling).

## Verification (commands run + results)
- `uv run ruff check .` and `uv run ruff format --check .`: pass.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: pass.
- Not verified: the scroll behaviour and the profile links on the live TikTok page (needs a real account).

## Follow-ups
- Run `manage.py tiktok_snapshot` on a real account and confirm `CHAT_LIST` and `CHAT_PROFILE_LINK`.
- If TikTok's list is virtualized (rows removed as you scroll), rows are read only at the end and some would be missed; revisit then.

## Docs to update after merge
- `docs/architecture/components/inbox.md`: the browser connector scrolls the chat list before reading, and keys a chat on the profile link username, else the @name, else the display name.
- `docs/testing/strategy.md`: add the new browser-page tests (scrolled list, stable handles).
- `docs/security/threat-model.md`: no new rows.
- `docs/backlog.md`: no items closed; add "virtualized chat list" with the trigger "chats missing below the first screen after a real check".
- New env vars: none.
