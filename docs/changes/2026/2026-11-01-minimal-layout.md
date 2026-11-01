# Minimal layout: one column, plain top bar, one main action
- Date: 2026-11-01
- Type: feat
- Related: replaces the look in [2026-11-01-homeshare-gui.md](2026-11-01-homeshare-gui.md)
## Problem
The previous look had an oversized hero with a highlighted headline and a progress ring, Send now shown three times, wide and narrow columns mixed on one page, tab labels that wrapped on a phone, and a login form whose password field touched its button. `assets/css/app.css` was 1,227 lines of stacked overrides, most of them for pages that no longer exist.
## Approach (and alternatives rejected)
- Three layouts were drawn with the same content and shown to an independent reviewer, who used each at 320, 390, 768 and 1280 px, in light and dark, and measured tap targets and contrast:
  - A: top bar, one column, list first.
  - B: left sidebar, four number cards, two columns.
  - C: centred status card with bottom tabs.
  A scored best overall. C kept chat state visible on a phone but broke on a laptop; B hid the app name and state on a phone and looked like an admin template.
- Built A, with the two-line phone rows and large Send now from C and the "What to send" summary idea from B.
- `assets/css/app.css` rewritten (about 400 lines): one 760px column, one accent colour, green / amber / red only for done / waiting / failed, no gradients, no highlighter marks, no tilt or count-up motion. Control borders are at least 3:1; tap targets are at least 44px on a phone; dark mode follows the device.
- `templates/streaks/dashboard.html`: a status card (one sentence and a progress bar), then the Send now panel (the only filled button), top streaks, a small weekly chart, a collapsed "What to send" form, recent sends. Wording is "sent" everywhere.
- `templates/base.html`: plain top bar; on a phone the tab bar is fixed to the bottom and Log out stays in the bar.
- `assets/js/ui.js`: only the bar chart readout, the meter fill and the profile card remain.
- `config/pwa.py`: manifest colours follow `--bg` and `--ink` (a test requires it).
- Merged the default branch's on-demand profile card (`inbox:profile`) as is; its sliding tab pill is dropped with the old tab bar, so `ui.js` and the stylesheet keep this branch's versions.
- Rejected: a sidebar (poor phone result); keeping the old file and adding an override layer (that is how it got to 1,227 lines).
## Files touched
`assets/css/app.css`, `assets/js/ui.js`, `config/pwa.py`, `templates/base.html`, `templates/layouts/auth.html`, `templates/streaks/dashboard.html`, `templates/inbox/inbox.html`, `docs/INDEX.md`.
## Verification
- `ruff check` and `ruff format --check`: clean. `manage.py test` with `DEBUG=true` (as CI sets it): 190 tests; one failed on the first run because the dashboard lost the "Auto-reply is on" wording, restored in the template; `streaks` and `accounts` then passed (102 tests). The full suite was re-run after that fix: 190 tests, OK; after merging the default branch (which adds 3 tests): 193 tests, OK, and the profile card was opened in Chromium at 390 px.
- Every signed-in page and the login page rendered in Chromium at 1280 and 390 px, light and dark, with demo data: no horizontal overflow, no console errors.
- Not verified: a real phone and the iOS safe area, screen readers, the 320 px width on the real pages, and the error pages. The Auto-reply page was not viewed with the schedule enabled.
## Follow-ups
Check the error pages and the Auto-reply page with the schedule enabled.
