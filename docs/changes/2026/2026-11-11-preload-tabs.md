# Preload a tab's page before it is clicked
- Date: 2026-11-11
- Type: perf
- Related: changes/2026/2026-11-01-boost-tab-links.md, changes/2026/2026-11-04-faster-tab-switching.md, security/threat-model.md (T23)

## Problem
A tab click waits for a whole round trip to the server before the page changes. On the free Render plan with a remote Postgres that is several hundred milliseconds even after the query fix of 2026-11-04. The tab pill already moves on click, but the page behind it still arrives late.

## Approach (and alternatives rejected)
- `assets/js/preload.js` (signed-in pages only). When the owner shows they are about to open a tab, its page is fetched in the background with the same `HX-*` headers htmx sends for a tab click. Intent means the pointer resting on the tab for 65 ms, keyboard focus, or a finger touching it. The current tab is not preloaded, and nothing is preloaded when the device asks to save data.
- When the click comes, the script catches `htmx:beforeRequest` for that tab link, cancels the request and swaps the preloaded `#main` in with `htmx.swap()`. It pushes history the way htmx does, first marking the page being left so Back works. Title, scroll to top and `htmx:afterSettle` (which every page script listens to) behave as before. A preload still on its way is awaited, not repeated.
- Kept honest:
  - A preloaded page is used once and shown only within 10 s.
  - Any non-GET `fetch` (send results, chat import, remove, helper calls) or htmx request drops every preload, both when it starts and when it ends, so a preload fetched mid-save is never shown.
  - A failed or redirected preload (signed out) falls back to the normal htmx request.
- Kept private: preloads live in the tab's memory only. The never-cache headers from `config/middleware.py` stand, and the service worker skips `HX-Request` requests.
- Rejected:
  - The htmx preload extension: a new dependency, and in htmx 2 it relies on the browser's HTTP cache, which signed-in pages correctly forbid.
  - Preloading every tab as soon as a page opens: two or three extra page renders per view on the free plan, most never used.
  - Allowing `Cache-Control: private, max-age` for tab requests: it would put signed-in pages in the disk cache.

## Files touched
- `assets/js/preload.js` (new), `templates/base.html`
- `inbox/tests/test_preload_tabs.py` (new)
- `.github/workflows/ci.yml`: installs Chromium, so this and the other browser tests run in CI instead of skipping (approved by the owner)
- `docs/INDEX.md`, `docs/architecture/overview.md`, `docs/security/threat-model.md`, `docs/testing/strategy.md`

## Verification (commands run + results)
- `DEBUG=1 TIKTOK_ADAPTER=fake uv run python manage.py test`: 488 tests, OK. `uv run ruff check .` and `uv run ruff format --check .`: pass. `node --check assets/js/preload.js`: OK.
- `inbox/tests/test_preload_tabs.py` (real Chromium, live test server), 5 tests, run 3 times, OK each time:
  - hover sends one preload and the click sends nothing more; URL, title, active tab and a single `#main` are correct, with no full reload and no JS errors
  - Back returns to the Dashboard
  - a POST between hover and click makes the page be asked for again
  - an aborted preload falls back to the htmx request
  - the current tab is not preloaded
- With the script tag removed, the three tests that depend on the preload fail, as they should.
- Rough timing in the same harness, with the server slowed by 400 ms, from click to page shown:
  - 670-800 ms with preload, 1110-1250 ms without
  - about the whole server delay is saved
  - both figures include roughly 650 ms of Playwright's own click and wait overhead
- Not verified:
  - the live Render site
  - a real phone (the touch path was not driven by hand)
  - Safari and Firefox (tests use Chromium only)

## Follow-ups
- None needed. If the Render instance struggles with the extra requests, raise `HOVER_MS` in `preload.js`.
