# Dashboard gives Nyro's scene its height back
- Date: 2026-12-13
- Type: fix

## Problem
After the all-accounts work the card under Nyro's scene held the title, the sentence, three buttons, the "Send all to" ticks, Send all, Read all, two help lines and a progress bar. It took about two thirds of the stage, so the 3D scene was small (about 434 px high at a 1440 x 880 window). While a send ran the progress showed twice: inside Send now ("Sending 4 of 55") and in a bar at the bottom of the card.

## Approach (and alternatives rejected)
- Layout "A, slim bar" (chosen from four mockups): the footer is one row, title and sentence on the left, Send now, Read now and See your streaks on the right, with less padding and a 26 px title.
- The Send all / Read all block (ticks, buttons, Resume, status, help) moves to a "Both accounts" section in the right column under Accounts. Same markup, same `data-` hooks, so `run-all.js` is unchanged. The section hides itself when the block is hidden.
- The dashboard no longer draws the bottom send progress bar (`_send_all.html` draws it only when it is not the dashboard's split button). The Streaks page keeps it.
- Rejected: a floating bar or dock over the scene (more height, but text over the picture), and a "More" tray.

## Files touched
- `templates/streaks/dashboard.html`, `templates/streaks/_send_all.html`, `assets/css/app.css`, `streaks/tests/test_views.py`.

## Verification (commands run + results)
- `uv run python manage.py test streaks inbox`: 624 tests, passed on the re-run (one browser test errored once on a login redirect in the first run and did not repeat).
- `uv run ruff check .` and `ruff format --check .`: clean.
- Rendered the dashboard in headless Chromium at 1440 x 900 with two accounts: the scene is 634 px high, the footer 110 px. Not seen on the real site, with a running send, or with one account.
