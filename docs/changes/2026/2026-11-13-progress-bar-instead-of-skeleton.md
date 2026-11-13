# A thin progress bar instead of skeleton blocks for slow page changes
- Date: 2026-11-13
- Type: fix
- Related: changes/2026/2026-11-13-page-transitions-and-load-speed.md

## Problem
When a page took longer than 150 ms (usual on the free Render plan), the old page was dimmed to 35 % and grey placeholder blocks were laid over it. The blocks did not match the layout of any page, so on the live site they looked like a rendering fault: a dimmed Streaks page with bars across the header and cards, and the tab pill already on the clicked tab (screenshot from the owner).

## Approach (and alternatives rejected)
- `assets/js/nav.js`: after the same 150 ms, the class `is-navigating` is set on `<html>` (and `aria-busy` on `#main`); it is removed when the new page is in place, or when a request fails.
- `assets/css/app.css`: while the class is on, a 3 px bar in the accent colour runs along the top of the window (fixed, transform only, eased towards 92 % and never to the end: the new page replaces it) and the old page dims to 70 %. In reduced-motion mode the animation is cut to nothing, so the bar stays as a short fixed line.
- Rejected:
  - A skeleton drawn per page: it looks best but is three layouts to keep in step with the pages.
  - Only raising the delay to about 400 ms: slow loads would still show the old blocks.

## Files touched
- `assets/js/nav.js`, `assets/css/app.css`
- `inbox/tests/test_page_transitions.py` (the skeleton test now checks the bar: shown for a slow page, not for a preloaded one, gone when the page lands)
- `docs/INDEX.md`, `docs/testing/strategy.md`

## Verification (commands run + results)
- `DEBUG=1 TIKTOK_ADAPTER=fake uv run python manage.py test`: see the pull request for the full-suite result. `uv run ruff check .` and `uv run ruff format --check .`: pass.
- `inbox/tests/test_page_transitions.py`: 8 tests pass.
- Looked at a screenshot of a slow load (3 s delay) in the light and the dark theme: the bar runs along the top, the pill is on the clicked tab, the page is only slightly dimmed, nothing else moves.
- Not verified: the live Render site, Firefox, Safari, a real phone.

## Follow-ups
- None.
