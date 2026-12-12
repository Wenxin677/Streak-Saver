# Faster end of the chat list
- Date: 2026-12-09
- Type: perf
- Related: changes/2026/2026-12-04-steadier-faster-chat-read.md, changes/2026/2026-12-02-faster-chat-read.md

## Problem
About half of a typical read was spent confirming the end of the list: 5 quiet rounds held to 12.5 s after the last new chat.

## Approach (and alternatives rejected)
- `scan.read_chats` ends the read after `FAST_END_ROUNDS` (2) quiet rounds and `FAST_END_S` (4 s) when the page shows it is the end: the scrollable box holding the rows is at its bottom (`END_STATE`), its height is the same as the previous round, and `InFlight` counts no pending fetch or XHR request. `LAST_STATS["fast_end"]` says which rule ended the read.
- Anything less certain keeps the old 12.5 s rule: a list that does not scroll, a page that cannot report requests, a request still pending, a height that changed.
- At least one nudged round (scroll back up, then down) has finished before the quick end can apply.
- No server change: `_drop_missing` is as before. A read that ended early would hide a non-streak chat it did not list until a later read lists it again (a streak chat needs two misses in a row).
- Helper version 27 to 28.
- Rejected: a request-free "network idle" for all request kinds (images and beacons would keep it from ever applying); ending on the bottom position alone (a slow load would be cut off).

## Files touched
- `laptop/scan.py`, `laptop/helper.py`
- Tests: `laptop/test_scan.py` (FastEndTests), `laptop/test_helper_scan.py`
- Docs: `docs/architecture/components/laptop-bot.md`, `docs/INDEX.md`

## Verification
- Same fake lazy list (230 chats, real Chromium): 8.1 s with the quick end, 17.0 s with it switched off, 230 chats both times.
- New tests: quick end called on a list at its bottom; a request still loading more chats (6 s) is waited for and all 20 chats read; a list that does not scroll and a page that cannot report requests keep the slow rule.
- Not verified: real TikTok. If its list loads more chats without a fetch or XHR request, or the list box is not what `END_STATE` finds, the quick end could stop a read early; check `rounds`, `stop` and `fast_end` in the read stats on the first real Connect.

## Follow-ups
- If a real read stops early, set `FAST_END_ROUNDS` high to switch the quick end off.
