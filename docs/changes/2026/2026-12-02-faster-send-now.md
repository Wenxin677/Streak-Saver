# Faster Send now (helper version 24)
- Date: 2026-12-02
- Type: perf
- Related: [send speed, helper version 21](2026-11-18-read-progress-renames-not-found-own-name.md), [one pass down the inbox](2026-11-05-send-in-one-pass-down-the-inbox.md), [laptop bot](../../architecture/components/laptop-bot.md)

## Problem
With 30 or more streak chats a run took about 2 to 5 minutes (estimated from the constants; not measured). Besides the fixed pause between chats, time went to name waits in 1 s steps, a second full sweep down the inbox for every chat that could not be found, later passes for chats that failed once, and small fixed waits. A message arriving during the pause could also shift the rows, so the click landed on the neighbouring chat.

## Approach
Pacing is unchanged: the pause between chats stays 1.5 s (`PAUSE_MS`) and the quiet check before typing (`settled_count`, at least 1 s) is not touched. It is the only guard against typing into the previous chat, and shortening it needs a positive check of which chat is open (unknown selectors).

- **Names polled every 0.25 s** (`scan.SETTLE_WAIT_MS` 250, `SETTLE_TRIES` 32, still 8 s in all; this part came with the faster chat read in helper version 23), so a name that loads is seen at once.
- **Rows with a profile link or @name are not waited for** while sending (`scan._read_settled(name_free=...)`): their key does not depend on the name. Connect still waits for every name.
- **The extra look for a chat never met** (it can only have jumped to the top) reads only the first rows, `sender.hunt_steps` scroll steps (one row per chat tried, plus 10, at 4 rows a step), instead of a whole second pass to the end of the list.
- **A chat that fails once is tried again right after the next pause** while its row is on screen, not on a later pass from the top. Every attempt counts toward the 5 failures in a row, so a dead window ends the run after 5 attempts, not 10 (the message says "tries"). If the chat's row has moved out of sight by then, it gets the same short look at the top rows as a chat never met.
- **The sticker is dropped after 2 failures in a row** (`STICKER_GIVE_UP`): the rest of the run sends the flame emoji at once, still listed as emoji sends. Only matters in sticker mode.
- **Smaller waits:** the first chat row is waited for with an event (up to 1 s, returns at once) instead of a 1 s poll; going to the top of an inbox that is already at the top waits for nothing; the sent message is confirmed with a 100 ms poll (was 250 ms).
- **Wrong-chat fix:** the pause now comes before the rows are read, so the row that is clicked is the row that was read.

Rejected: shorter `settled_count` (false "sent" risk), blocking images or fonts (looks unlike a person's browser), opening chats by URL (slower, unverified), parallel sends (a person cannot send in two chats at once), one shared browser window across Connect and Send now (bigger rewrite; maybe later). Left out on purpose: a pause measured from the last send (would change two tests that pin the 1.5 s pause), a mouse-wheel step at the list end (see Follow-ups). `wait_for_function` for the confirm poll was not used: it cannot see into shadow DOM the way the locators can.

## Files touched
`laptop/sender.py`, `laptop/scan.py`, `laptop/helper.py` (`HELPER_VERSION` 24), `laptop/test_sender.py`, `laptop/test_helper_scan.py` (version pin), `docs/architecture/components/laptop-bot.md`.

Tests changed because behaviour changed: the five-failures test (a chat is now tried twice before it counts as failed, so the run ends in the third chat), the retry test (now one trip down the inbox, order `a, a, b`), and the version pin. The 1.5 s pause, the 0.4 s and full scroll waits and the emoji-confirm tests are unchanged. New tests: the extra look takes few steps, the click hits the row read after the pause, a link row is not waited for, the sticker give-up and its reset, the top-of-list wait, the 100 ms poll.

## Verification
- `DEBUG=1 uv run python manage.py test laptop`: 275 tests, run before the version pin was updated: all passed except that pin; `laptop.test_helper_scan`, `laptop.test_scan`, `laptop.test_updater` (119 tests) and `inbox.tests.test_laptop_install` then passed. These run in a real Chromium on test pages.
- `uv run ruff check laptop` and `ruff format --check laptop`: clean.
- Not verified: anything against the real TikTok site. The time saved is an estimate from the code: about 15 to 25 s on a typical 35-chat run, 30 to 55 s more when a chat is missing, 5 to 30 s per chat that fails once. Compare the `helper.log` line "Nyro sent X of Y chats in Z s" before and after.

## Follow-ups
- A real send before and after helper version 24, to measure.
- `sender.scroll_step` does not use the mouse wheel that Connect uses (`scan._wheel`); a list that loads more only on a real wheel event might not reach chats below the first batch. Unverified.
- The pause measured from the last send, and keeping one browser window for Connect and then Send now, are possible later changes.
