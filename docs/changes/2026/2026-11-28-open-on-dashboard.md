# A new tab opens on the dashboard
- Date: 2026-11-28
- Type: change
- Related: [page transitions](2026-11-13-page-transitions-and-load-speed.md)

## Problem
- A tab opened on a main page other than the dashboard (a restored tab, a typed address) stayed there.

## Approach
- `nav.js` sends the first load of a tab to the dashboard when it opens on another main tab. A `sessionStorage` flag marks the tab as opened, so a refresh, Back, Forward and later visits keep their page.
- Side effect: a direct link such as `/inbox/` opened in a fresh tab lands on the dashboard.

## Files touched
- `assets/js/nav.js`; test in `inbox/tests/test_page_transitions.py`.
