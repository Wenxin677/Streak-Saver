# Boost the tab links so switching tabs does not reload the page
- Date: 2026-11-01
- Type: perf
- Related: docs/architecture/overview.md

## Problem
Every tab click was a full page load: the browser re-parsed the head, CSS and scripts, and the server redid the session and page queries. On the free Render plan this felt slow.

## Approach (and alternatives rejected)
- `hx-boost` on the two nav bars only (top tabs, mobile tab bar). htmx fetches the page and swaps the body, and the URL, title and Back button still work.
- The page setup in `ui.js` and `app.js` (tab pill, counters, bars, tilt, profile card, toasts, time zone hint) now also runs after a body swap.
- `historyCacheSize` is 0, so htmx keeps no page snapshots in localStorage (signed-in pages must not outlive the session). Back refetches.
- Rejected: boosting the whole body (would also catch downloads and the log-out form).
- This does not fix a sleeping free service or a slow database; it only removes the reload cost.

## Files touched
- `templates/base.html`, `assets/js/app.js`, `assets/js/ui.js`

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test`: 194 tests, OK. `ruff check` and `ruff format --check`: pass.
- Headless Chromium against a local server (fake adapter): Settings and Dashboard clicks caused 0 full reloads, no JS errors, URL, title and active tab updated, Back worked.
- Not verified: the live Render service, and the mobile tab bar by hand.

## Follow-ups
- Slowness on the first click after idle is the free plan sleeping; see docs/architecture/components/deployment.md.

## Docs to update after merge
- `docs/architecture/**`, `docs/security/**`, `README.md`, `.env.example`: no changes.
