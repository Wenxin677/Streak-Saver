# Settings: remove the cookie form and the terminal steps
- Date: 2026-11-04
- Type: change
- Related: ADR-0004, ADR-0005, docs/architecture/components/inbox.md

## Problem
The Settings page felt crowded. The owner asked for the cookie section and the terminal steps to go.

## Approach (and alternatives rejected)
- `connection.html`: removed the "connect the server with a cookie" section (paste form, saved-session upload, cookie steps) and the first-time-setup/terminal section. The helper card keeps one line: first-time `git pull` + `uv sync --group laptop`, then double-click a launcher. The start and capture commands stay in the page's error messages (data attributes), so a missing helper or missing pictures still tells the owner what to run.
- `_account_card.html`: the card shows only for an already-connected account, with Test connection and Disconnect. The Replace link and the "Connect TikTok" prompt are gone.
- Left alone on purpose: `services.connect()`, the view's paste/upload POST handling, forms, ADR-0004. They are unreachable from the page now but removing them is a bigger change.
- Rejected: collapsing instead of removing (done in the previous change; the owner wanted them gone).

## Known consequence
Dashboard, Streaks and the hand-edit page still say "Connect TikTok" and link to Settings, which can no longer connect. Send now and Check inbox need a server connection, so they cannot be used by an account that is not connected. The laptop bot does not need one.

## Files touched
`templates/inbox/connection.html`, `templates/inbox/_account_card.html`, `inbox/tests/test_manual_streaks.py`, docs (this note, inbox.md, laptop-bot.md, INDEX).

## Verification (commands run + results)
- Settings page tests rewritten for the removed UI (page has no cookie form or terminal steps; connected account keeps Test connection and Disconnect). `ruff check` / `format`: clean.
- Full suite: 307 tests; the 2 that failed asserted the removed UI (paste error text, Replace button) and were updated, then re-run OK together with the Settings tests.
- Not verified: the page in a browser.

## Follow-ups
- Decide what the "Connect TikTok" prompts on Dashboard/Streaks/edit should say now, or remove the web check/Send now flow and the dead connect code.

## Update: prompts reworded
Dashboard, Streaks and the hand-edit page, and the two "Connect TikTok first." error messages (`inbox/views.py`, `streaks/views.py`), now point at the laptop bot in Settings (`#laptop`). The Settings heading for an unconnected account reads "Laptop bot". README and deployment.md carry a note that the cookie steps are no longer on the page. Tests that matched the old wording were updated. 152 tests across `streaks` and the touched `inbox` modules: OK; lint clean. Not verified in a browser.
