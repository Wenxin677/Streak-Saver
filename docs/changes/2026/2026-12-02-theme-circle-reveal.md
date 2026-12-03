# Circular reveal for the light / dark switch
- Date: 2026-12-02
- Type: feat
- Related: [2026-11-04-theme-toggle.md](2026-11-04-theme-toggle.md)
- Status: superseded by [2026-12-03-theme-switch-no-view-transition.md](2026-12-03-theme-switch-no-view-transition.md)

## Problem
The theme flipped instantly. The browser bar colour (`meta theme-color`) stayed light blue in dark mode.

## Approach (and alternatives rejected)
`assets/js/theme.js` runs the change inside `document.startViewTransition` and grows the new theme as a circle from the pressed toggle (450 ms, `--ease-out`). While it runs, `<html>` carries `vt-theme`: the bar and page lose their view-transition names so they belong to the root picture, and the pressed toggle gets its own layer so its icon turns crisply above the circle. Without view transitions, with reduced motion, or while a reveal is running, the theme changes at once (a press during a reveal is ignored). The sun and moon are stacked in a `.theme-icon` and turn into each other with transform and opacity; the turn is enabled only after first load (`theme-ready`). `theme-color` is set from the `--bg` token on load and on every change. No inline styles: only classes and the Web Animations API. Rejected: diagonal wipe (ignores the pressed toggle), staggered colour fade (repaints every element each frame), icon-only (barely visible).

## Files touched
`assets/js/theme.js`, `assets/css/app.css`, `templates/base.html`, `templates/layouts/auth.html`, `inbox/tests/test_theme_transition.py`.

## Verification (commands run + results)
- ruff check and format clean; new browser tests pass in Chromium: both directions, saved dark choice (no transition on load), reduced motion, profile dialog toggle, sign-in toggle, theme-color equals `--bg`.
- Screenshots mid-reveal on the sign-in page, light to dark and back: circle grows from the toggle.
- Not verified: Safari and Firefox, a phone, the installed PWA, and a page change started during a reveal (the browser skips the older transition; the page still ends in the right state).

## Follow-ups
- The manifest `theme_color` (`config/pwa.py`) stays the dark ink colour; it is only used by installed apps.
