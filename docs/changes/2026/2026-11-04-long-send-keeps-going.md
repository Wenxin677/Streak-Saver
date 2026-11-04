# Long Send now runs stop partway
- Date: 2026-11-04
- Type: fix
- Related: architecture/components/laptop-bot.md
## Problem
With about 50 streak chats, Send now sent to most and then stopped. Likely causes found by reading `laptop/sender.py` (the real TikTok page was not available): the chat list was only ever scrolled down, so a chat higher up that TikTok had dropped from the page was reported as gone, each miss started another long scroll, there was no pause between chats, and any crash or closed window threw away the list of chats already sent, so the site recorded nothing.
## Approach (and alternatives rejected)
Each chat is now looked up from the top of the list, scrolling down a step at a time, with a cap on scrolls. A 2.5 s pause separates chats. After 5 failures in a row the run ends and the chats not tried are left unmarked, so the next Send now offers them. A crash or closed window after some sends returns those sends with a problem text. The Send now toast now shows the problem text next to the counts. Rejected: raising the scroll limits only (does not fix the lost list).
## Files touched
`laptop/sender.py`, `laptop/test_sender.py`, `assets/js/send-all.js`, `docs/architecture/components/laptop-bot.md`, this file.
## Verification
- `DEBUG=1 uv run python manage.py test laptop`: 162 tests pass (new: pause, early stop, failure count reset, stop, crash and closed window keep sends).
- `ruff check` clean; changed files formatted.
- **Not verified:** the real TikTok page. Whether TikTok drops rows, and whether it limits rapid sends, is a guess from the code. Try Send now on the full list and report the toast text.
## Follow-ups
If it still stops, read `helper.log` for the traceback. The pause and failure limit are `PAUSE_MS` and `MAX_FAILS_IN_A_ROW` in `laptop/sender.py`.
