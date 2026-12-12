# ADR-0013: Read timing in the scan stats
- Status: accepted
- Date: 2026-12-12
- Relates to: [ADR-0009](ADR-0009-connect-reads-chats-in-laptop-browser.md); plan [T01](../plans/chat-read-speed/T01-timing-log.md)

## Context
The chat read is being made faster (see [the plan](../plans/chat-read-speed/README.md)). Nothing says where its time goes, so a speed change cannot be measured. The helper already returns read diagnostics in `stats` of `GET /scan`.

## Decision
- `scan.LAST_STATS["times"]` holds whole milliseconds per phase: `launch_ms` (browser launch), `load_ms` (page load until the first chat row; a sign-in wait counts here), `names_ms` (waits for row text and for names before the last new chat), `scroll_ms` (scrolling before the last new chat), `end_ms` (last new chat to the stop: the end-of-list wait), `total_ms` (all of `_scan_once`, window close included). The phases do not overlap, so they add up to about `total_ms`.
- The helper passes `times` through `GET /scan` `stats`. `helper.clean_times` keeps only the six known keys with an `int` (not `bool`) from 0 to 3,600,000; a result with nothing left sets no `times` key.
- The save is timed by the page that posts `POST /inbox/import/` (`assets/js/laptop.js`, `assets/js/autoread.js`), because the helper never sees the import. It is kept in this browser's `localStorage` key `nyroReadSave` as `{"ms", "at"}`.
- Settings shows one line, "Last read: ...", built with `textContent`. It is the helper's last read, whichever account it was for. It stays hidden when the helper sends no `times`, the helper is busy or refuses, or the number is out of range.
- `HELPER_VERSION` goes 28 to 29. The site makes no version check: an older helper sends no `times`.

## Alternatives considered
- A new helper endpoint: not needed, `stats` already carries read diagnostics.
- Storing times on the server (model field, migration): not needed to measure speed; rejected to avoid a schema change.
- Reusing the picker's scan numbers (`scanQuery`, `_scan_details`): they describe the chats, not time.

## Consequences (good and bad)
- Good: later tasks can be compared with real numbers; no schema, endpoint or dependency change; no wait or stop rule changes.
- Bad: the save time is per browser and lost if site data is cleared; `localStorage` may be unavailable (private mode), then the save part is left out.
- Bad: with `reopen_to_sign_in` two reads run and the times are those of the second.
- Unverified against the real site: no real read has been timed yet.
