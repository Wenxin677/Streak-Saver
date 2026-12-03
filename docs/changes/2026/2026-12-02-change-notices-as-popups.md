# Change notices as pop-ups
- Date: 2026-12-02
- Type: feat
- Related: changes/2026/2026-11-27-dashboard-shows-new-renamed-missing-chats.md

## Problem
The dashboard's "Changed" card (a contact changed their name or picture) stayed on the page until dismissed. It took room and pushed the rest of the page down.

## Approach (and alternatives rejected)
- `templates/streaks/dashboard.html`: the card is now a hidden `[data-change-notices]` holder. Each notice is its existing Dismiss form (`inbox:dismiss_change`, `back=home`) with the message in `[data-msg]`. More than `NOTICES` (5, `streaks/views.py`) gives one extra pop-up with an "N more changed" link to the All chats tab.
- `assets/js/change-toasts.js` (loaded in `templates/base.html`): takes the holder out of the page and shows each notice as a pop-up in the top-right corner, one every 600 ms. Each springs in, counts down 4 s along a bottom bar (paused while hovered), then fades and folds away; the x closes early.
- Closing one (timer or x) sends its Dismiss form with `fetch` (redirect not followed), so it stays dismissed after a reload. A pop-up still open when the page is left is not dismissed and shows again.
- `assets/css/app.css`: pop-up, bar and leave animations. Reduced motion skips the animations and hides the bar but keeps the 4 s timer.
- Rejected: keeping the card with auto-hide (still takes room and shifts the page); dismissing only on screen (the notice would return on reload); a new JSON dismiss endpoint (a public API change, not needed).
- Unchanged: New chat questions and "Chat not found" stay cards, because they need an answer.

## Files touched
- `templates/streaks/dashboard.html`, `templates/base.html`, `assets/js/change-toasts.js`, `assets/css/app.css`, `inbox/tests/test_change_toasts.py`, `docs/`

## Verification
- ruff: clean.
- `inbox.tests.test_change_toasts` (5 real-Chromium tests) passes normally and three times in a row with the CPU saturated. Its first CI run failed: Playwright acted after the 4 s timer had already ended on a slow runner. Fixed by `data-change-life` on `<body>` (milliseconds, default 4000), which the tests set to hold a pop-up open or shorten it, by returning from `goto` at `domcontentloaded`, and by dispatching the hover in the page.
- `inbox.tests.test_change_notices`, `streaks.tests.test_views`: OK.
- Full local suite: 693 tests, one timing flake in a preload test that passes alone; the pull request's CI runs the full suite.
- Not verified: Safari, Firefox, a real phone, the live Render site.

## Follow-ups
- None.
