# Theme switch no longer uses a view transition
- Date: 2026-12-03
- Type: fix
- Related: [2026-12-02-theme-circle-reveal.md](2026-12-02-theme-circle-reveal.md)

## Problem
After the circular reveal shipped, the dashboard tab showed Chrome's "Aw, Snap! STATUS_BREAKPOINT" (a browser-process failure, not a JavaScript error) around the light / dark switch.

## Approach (and alternatives rejected)
`assets/js/theme.js` now sets `data-theme`, saves it and updates the bar colour and toggle labels directly. No `document.startViewTransition`, no clip-path animation, no `vt-theme` class, no `view-transition-name` on the toggle. Chosen on reliability over effect: the reveal was the only same-document view transition over the whole page in the theme path, and it can overlap the tab-change transitions of `nav.js`. Rejected: keeping the reveal behind guards (cannot be shown to fix a crash that did not reproduce).

## Files touched
`assets/js/theme.js`, `assets/css/app.css`, `inbox/tests/test_theme_transition.py`.

## Verification (commands run + results)
- Before the change, in headless Chromium (Linux): about 100 toggles, rapid presses, the dialog toggle, tab changes during a reveal, a 60-toggle memory check: no crash, no error, no leak. The crash was NOT reproduced, so the root cause is an inference, not a confirmed fact.
- After: ruff clean; `inbox.tests.test_theme_transition` passes (both directions, saved choice, reduced motion, profile dialog, sign-in page, 41 rapid presses plus reload, switching during tab changes; asserts no view transition starts and no page crash).
- Not verified: the owner's Windows Chrome, where the crash showed. If it still crashes, record the `chrome://crashes` ID and test with hardware acceleration off.

## Follow-ups
- Restore an animated switch only if it can be reproduced and shown safe on the owner's browser.
