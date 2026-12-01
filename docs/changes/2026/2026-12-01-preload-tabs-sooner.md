# Preload tabs sooner
- Date: 2026-12-01
- Type: perf
- Related: changes/2026/2026-11-11-preload-tabs.md

## Problem
The tab preload waited 65 ms of hover before fetching, so a quick hover-and-click often left little head start.

## Approach (and alternatives rejected)
- `assets/js/preload.js`: hover delay 65 ms to 20 ms; a press (`pointerdown`) now starts the fetch at once; a preloaded page is kept 20 s (was 10 s).
- Unchanged: the page is used once, dropped on any write, kept in memory only, skipped when the device asks to save data.
- Rejected: preloading every tab when a page opens (extra renders on the free plan, as before); 30 s or longer (the laptop helper reports sends without going through this tab, so figures could be old).

## Files touched
- `assets/js/preload.js`, `docs/INDEX.md`

## Verification
- `node --check assets/js/preload.js`: OK. `inbox/tests/test_preload_tabs.py` (real Chromium): 5 tests, OK.
- Not verified: the live Render site, a real phone, Safari and Firefox.

## Follow-ups
- If Render struggles with the extra requests, raise `HOVER_MS` again.
