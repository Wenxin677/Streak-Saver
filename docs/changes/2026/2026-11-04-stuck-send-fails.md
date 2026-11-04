# A stuck Send now fails instead of pausing
- Date: 2026-11-04
- Type: fix
- Related: 2026-11-04-long-send-keeps-going.md, architecture/components/laptop-bot.md
## Problem
After the last fix, Send now still stopped at about 40 of 51, this time as a pause with no message. A step that never finishes (or a very slow run) left the button on "Sending…" with no result.
## Approach (and alternatives rejected)
In `laptop/sender.py` every browser step now times out after 15 s (`STEP_TIMEOUT_MS`) and looking for one chat gives up after 45 s (`FIND_SECONDS`), so a stuck chat counts as failed and the run goes on or ends through the 5-in-a-row rule. In `assets/js/send-all.js` a run longer than 60 s plus 20 s per chat is told to stop, with a toast; if it still does not end 60 s later the button is released with "The send is stuck". Rejected: killing the browser from another thread (Playwright's sync API is not thread-safe).
## Files touched
`laptop/sender.py`, `laptop/test_sender.py`, `assets/js/send-all.js`, this file.
## Verification
- `DEBUG=1 uv run python manage.py test laptop`, `ruff check`, `ruff format --check`: see the pull request.
- **Not verified:** the real TikTok page, and what actually pauses at about 40. The button logic was only syntax-checked (`node --check`), not driven in a browser.
## Follow-ups
If it still pauses, the toast now names a stop or a stuck run; then read `helper.log`. Live progress ("41 of 51") is not built.
