# Steadier, slightly faster chat read
- Date: 2026-12-04
- Type: fix
- Related: changes/2026/2026-12-03-chat-names-not-messages.md, changes/2026/2026-12-02-faster-chat-read.md

## Problem
Two things in the chat read: an activity line such as "Mia sent a video" or a lone "Sticker" could still pass as a chat name, and a chat first read before its picture or name label had loaded kept that empty copy for the whole read. The read also did work it threw away (the streak badge walk over every element of every row) and checked for changes only every 100 ms and name loads every 250 ms.

## Approach (and alternatives rejected)
- `selectors.READ_ROWS` has an optional last argument `withBadge` (default true, so the server-side tests and callers are unchanged). The laptop read passes false: the badge is never used there.
- `ACTIVITY` (`scan.py`) and `activity` (`READ_ROWS`) also match "<word> sent/shared/replied to/reacted to a/an/you/your/the ...". A new `MEDIA_WORD` ("Sticker", "[Video]", "Voice message", ...) drops a row only when it has no link and no @name, so a contact really named "Video" with a link is kept.
- `scan._fill_in`: a later read of the same chat fills in an empty picture, or a name label that was missing. It never replaces what was kept.
- Polling: `POLL_MS` 100 to 50; `SETTLE_WAIT_MS` 250 to 100 with `SETTLE_TRIES` 32 to 80, so the name wait still ends after 8 s.
- Helper version 26 to 27.
- Not done, on the owner's choice (no risk to the site): a shorter end-of-list wait (the 12.5 s quiet time is about half of a typical read), which would also need a server safeguard in `_drop_missing`.
- Rejected as risky without the real page: `wait_for_function` (it does not reach into shadow DOM the way Playwright's locator does), lowering `SETTLE_TRIES` (messages read as names), and keying by picture to join a chat first seen without a link.

## Files touched
- `inbox/adapters/selectors.py`, `laptop/scan.py`, `laptop/helper.py`
- Tests: `laptop/test_scan.py`, `laptop/test_helper_scan.py`, `inbox/tests/test_browser_page.py`
- Docs: `docs/architecture/components/laptop-bot.md`, `docs/INDEX.md`

## Verification
- `DEBUG=true uv run python manage.py test laptop inbox streaks`: 760 tests; the one failure was the version pin (26), updated to 27; the changed modules were re-run and pass. `ruff check` and `ruff format --check` clean.
- Measured, 300 synthetic rows in real Chromium: one `READ_ROWS` read 46.4 ms with the badge walk, 39.7 ms without, same names and rows. That is a small gain; the saving per read from the faster polling was not measured. A real read's time is dominated by TikTok's loading and the end wait, which were not changed.
- Not verified: real TikTok markup, so no real before/after read time.

## Follow-ups
- Time a real read (rounds and `stop` in `LAST_STATS`) before deciding on the end-of-list change.
