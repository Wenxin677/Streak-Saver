# Smooth page changes between tabs, and a lighter first load
- Date: 2026-11-13
- Type: perf
- Related: changes/2026/2026-11-11-preload-tabs.md, changes/2026/2026-11-01-boost-tab-links.md, security/threat-model.md (T23, T24)

## Problem
- A tab click swapped the page body with no transition, Back and Forward replaced the whole `<body>` (the tab pill was left empty and the profile card stopped opening), quick clicks could leave the address bar on a different page than the one shown, Back did not return to the scroll position, and a slow page gave no sign that anything was happening.
- Loading: HTML was sent uncompressed (the Streaks page is 245 KB), static files had a 60 s cache (about 13 conditional requests per revisit), the font was found late (layout shift of 0.24 on Streaks and 0.34 on Settings).

## Approach (and alternatives rejected)
- `assets/js/nav.js` (new, signed-in pages) owns tab clicks, Back and Forward:
  - The tab links are plain links now (no `hx-boost`), so without the script a click loads the page the usual way. The script fetches the page (the preloaded one when there is one) and swaps `#main` with `htmx.swap`.
  - The newest navigation wins: each click or history step gets an id, older fetches are aborted, an older page is never shown. Swaps run one at a time and the newest waits its turn; htmx picks its swap target when the swap starts, so two overlapping swaps could land in a page already on its way out.
  - Back and Forward: `htmx:historyCacheMiss` is cancelled and only `#main` is swapped, so the bar, tab pill and profile card are not rebuilt. Every history entry is marked for htmx; a request that fails is retried once, then the page is loaded plainly (with a console warning saying why).
  - Scroll: a click goes to the top, Back returns to where the page was (kept in memory by address; htmx rewrites `history.state` on Back, so it cannot hold it). `history.scrollRestoration` is manual because the browser's own restoration moved the page again afterwards; reload and Back from another document use a position kept in `sessionStorage` (path and number only).
  - Skeleton (replaced by a thin progress bar the same day, see changes/2026/2026-11-13-progress-bar-instead-of-skeleton.md): grey blocks over a dimmed page, only when a page takes longer than 150 ms; `aria-busy` is set meanwhile.
- `assets/css/app.css`: the page change is a view transition of `#main` only: the old page fades out (140 ms) while the new one fades in with a 10 px slide the way the tabs run (right for a later tab, left for an earlier one, 8 px up when unknown), about 300 ms in all; only opacity and transform animate. The root layer does not animate and `::view-transition` lets clicks through. Browsers without view transitions get the same slide as a CSS animation. `prefers-reduced-motion` shortens every animation to nothing.
- Tabs: one font weight for every tab (a bolder current tab changed its width under the pill), press and hover feedback, the pill also animates height and is placed again when the font arrives.
- `config/settings.py`: `GZipMiddleware` (the only secret in a page is the CSRF token, which Django masks with a fresh pad on every response, so BREACH has nothing stable to recover), and hashed, immutable-cached static files (`CompressedManifestStaticFilesStorage`) when `DEBUG` is off. With `DEBUG` on (local runs and CI) the plain compressed storage stays: the test runner turns `DEBUG` off by itself and would find no manifest.
- `templates/base.html`: the font is preloaded.
- Rejected:
  - htmx boost plus `globalViewTransitions`: htmx fixes the swap target when the request starts, so a quick second click swapped into a page already gone while the address still changed (reproduced with random response delays, three bad rounds in fourteen on every seed).
  - Delaying the swap for an exit animation (`swapDelay`): it blocks navigation; the view transition fades out without waiting.
  - `content-visibility: auto` on the chat cards to speed up the Streaks swap: measured slower (median 1.5 s against 1.1 to 1.3 s at 4x CPU).
  - Loading each page's scripts only on that page: tab swaps replace only `#main`, so a script in `<head>` would not load when arriving through a tab; the saving (about 9 KB gzip) is not worth the risk.

## Files touched
- `assets/js/nav.js` (new), `assets/js/preload.js`, `assets/js/ui.js`, `assets/js/app.js`, `assets/css/app.css`
- `templates/base.html`, `config/settings.py`
- `inbox/tests/test_page_transitions.py` (new), `inbox/tests/test_preload_tabs.py` (the failed-preload test: the fallback request is a fetch now, and only the preload is aborted)
- `docs/INDEX.md`, `docs/architecture/overview.md`, `docs/security/threat-model.md`, `docs/testing/strategy.md`

## Verification (commands run + results)
- `DEBUG=1 TIKTOK_ADAPTER=fake uv run python manage.py test`: the full suite passed except the new burst test, which failed only under load; its cause was the live test server sharing one in-memory SQLite connection between threads (`InterfaceError`), not the page. The transition tests now answer one request at a time; the whole class then passed 3 times in a row with three busy loops competing for the CPU. `uv run ruff check .` and `uv run ruff format --check .`: pass.
- `inbox/tests/test_page_transitions.py` (real Chromium, 7 tests): Back and Forward swap only `#main` and the header keeps working (pill on the right tab, profile card opens, no reload); Back returns to the scroll position; quick clicks and Back/Forward bursts end with address, page and active tab agreeing and the pill on it; the skeleton shows for a slow page and not for a quick one; the slide direction follows the tab order; no layout shift (under 0.02) across three tab switches; navigation works with reduced motion. Random click and history walks with random server delays (4 seeds of 14 rounds, plus 25-round walks): no mismatch, no full reload, no page error.
- Production-like server (DEBUG off, collected static files, gunicorn, one run of the measuring script, medians of 3, localhost so network time is about zero):
  - Streaks HTML on the wire 245 KB to 11.5 KB; whole page, cold, 325 KB to 97 KB. Settings 139 KB to 106 KB. Dashboard 96 KB to 91 KB.
  - Layout shift (cold): Streaks 0.24 to 0, Settings 0.34 to 0, Dashboard 0.001 to 0.
  - LCP (cold): Streaks 268 ms to 188 ms, Dashboard 172 to 156, Settings 176 to 144 (noisy at this scale).
  - Static files now carry a one-year immutable cache; a revisit after the old 60 s window asks for none of them (not re-measured with an expired cache).
  - JavaScript and CSS grew by about 4 KB and 2 KB on the wire (`nav.js`, the transition rules), one more request.
  - Tab switch at 4x CPU, click to new page: unchanged, about 1.0 to 1.5 s (Streaks 1.48 s before, 1.57 s after). A CPU profile of the Streaks swap shows about 150 ms of JavaScript; the rest is the browser's own layout and paint of a 7,000 px page of about 120 cards (software rendering in this headless browser), including a 217 ms layout inside `scrollTo`. It was not made faster; the page change now fades in over it instead of changing abruptly.
- Not verified:
  - Firefox and Safari (Chromium only); a real phone; the live Render site with Postgres.
  - Core Web Vitals INP (no lab measure here).
  - Whether Render already compresses responses at its edge (then the gzip middleware saves little there).

## Review
An independent review of the branch found, and this change fixed: a late "settled" event of a swap given up on could clear the busy flag of a newer swap (now only the page the current swap put in place can end it); an answer with no `#main` (a proxy or maintenance page) was swapped in (now such an answer loads the real page plainly; test added); a scroll saved 150 ms late could be filed under the next page (the address is read when the scroll happens); a failed Back or Forward added a history entry (it reloads); links with `target` or `download` are left to the browser; `preload.js` did nothing if `nav.js` was missing; the service worker's cache name is bumped to `streak-saver-v2` because its precached URLs are hashed now. Every page and template was also rendered against the real hashed manifest on a production-mode server (no error). Not changed: the browser's own scroll restoration is off for every history entry (one saved position per tab session is kept for reloads), and the choice of storage class follows `DEBUG` as the comment in `config/settings.py` explains.

## Follow-ups
- After a keyboard-started page change nothing tells a screen reader that the page changed (the title changes); moving focus to the page heading or a polite live region would.
- If the Streaks page grows to many hundreds of chats, paginate or window the card grid; that is where the remaining swap time is.
- The `unhandledrejection` handler in `nav.js` hides only the browser's "Transition was skipped" rejection, which a quick second click causes on purpose.
