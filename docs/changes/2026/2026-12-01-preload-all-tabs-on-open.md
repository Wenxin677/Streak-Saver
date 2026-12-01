# Preload every tab when a page opens
- Date: 2026-12-01
- Type: perf
- Related: changes/2026/2026-11-11-preload-tabs.md, changes/2026/2026-12-01-preload-tabs-sooner.md

## Problem
A tab was preloaded only after hover, press or focus, so a click with no warning still waited for the server.

## Approach (and alternatives rejected)
- `assets/js/preload.js`: when a page has loaded, and after each tab swap, the other tabs are fetched in the background, one every 400 ms, starting when the browser is idle (at most 2 s wait). The current tab is skipped, and nothing is preloaded when the device asks to save data.
- Unchanged: a preloaded page is used once, kept 20 s in memory only, and dropped on any write. Hover and press still refresh a page that has expired.
- Cost: two or three extra page renders per view on the free Render plan, which the 2026-11-11 note had rejected. The owner asked for it now.
- Rejected: fetching all tabs at once (a burst of renders); a longer keep time (the laptop helper reports sends without going through this tab).

## Files touched
- `assets/js/preload.js`, `inbox/tests/test_preload_tabs.py`, `inbox/tests/test_page_transitions.py` (turns the open-time preload off: its slow-page test needs an un-preloaded tab), `docs/INDEX.md`, `docs/architecture/overview.md`, `docs/testing/strategy.md`

## Verification
- `node --check assets/js/preload.js`: OK.
- `inbox/tests/test_preload_tabs.py` (real Chromium), 6 tests, run 3 times, OK each time. The new one opens the dashboard, waits with no hover, sees the Streaks page fetched alone, and the click sends nothing more. The hover tests turn the idle fetch off so they still test hover.
- Not verified: the live Render site, load on the free plan, a real phone, Safari and Firefox.

## Follow-ups
- If Render struggles, raise `STAGGER_MS` or go back to fetching on intent only.
