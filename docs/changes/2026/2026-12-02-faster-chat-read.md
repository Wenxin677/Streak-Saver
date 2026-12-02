# Faster, steadier chat read
- Date: 2026-12-02
- Type: perf
- Related: changes/2026/2026-11-18-read-progress-renames-not-found-own-name.md

## Problem
Reading the chat list waited a flat 2.5 s after every scroll step, even when new chats appeared at once, and then waited 8 more rounds (about 20 s) to be sure the list had ended. Rows still loading their names were checked only once a second. A list already at its end gave no scroll event when scrolled to the end again, so it could stop short.

## Approach (and alternatives rejected)
- `laptop/scan.py`: after a scroll the read checks every 100 ms (`POLL_MS`) and moves on as soon as the rows change (count or last row's text); 2.5 s stays as the upper limit.
- A round that found nothing new nudges the list (up, a 60 ms pause, down) so a list sitting at its end fires a scroll event. The end is declared when nothing new has been found for 5 x 2.5 s of real time (was 8 rounds), so a row that changes without a new chat cannot end the read early (found in review).
- Rows still loading names are re-checked every 250 ms (was 1 s); the 8 s limit is the same.
- Helper version 22 to 23.
- Rejected: stopping at chats already known (TikTok orders by activity, so unchanged rows near the top do not prove the rest is unchanged; renames and removals would be missed); step-scrolling instead of jumping to the end (unknown whether the page drops rows; would add rounds).

## Files touched
- `laptop/scan.py`, `laptop/test_scan.py`, `laptop/helper.py`, `docs/architecture/components/laptop-bot.md`, `docs/INDEX.md`

## Verification
- `DEBUG=1 uv run python manage.py test laptop`: see the result in the hand-off message.
- New tests: the poll returns at once on a change and waits the limit otherwise; a list stuck at its end loads more only with the nudge (fails on the old code: 10 of 30 chats).
- Not verified: the real TikTok page and its timing; the speed-up is an estimate, not a measurement.

## Follow-ups
- Time a read on a real account before and after; if the end is missed on slow connections, raise `STALL_ROUNDS`.
