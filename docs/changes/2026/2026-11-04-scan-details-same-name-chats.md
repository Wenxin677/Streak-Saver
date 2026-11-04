# Scan details on the picker; same-named chats are no longer merged
- Date: 2026-11-04
- Type: fix
- Related: [TikTok order and harder scroll](2026-11-04-tiktok-order-and-harder-scroll.md)

## Problem
The owner still saw only 78 chats after the scroll fixes and could not tell why. One cause found by reading the code: a chat row with no profile link or @name is keyed by its name, so several chats with the same name (groups, repeated nicknames) were merged into one.

## Approach (and alternatives rejected)
- `laptop/scan.py`: rows without a link or @name that repeat a name in the same view are kept apart as `name`, `name#2`, ... (rows with a profile link still merge by link, as before). The read leaves `LAST_STATS`: rows seen, chats kept, same-name chats kept apart, nameless rows left out, scroll rounds, and why it stopped (`end`, `limit`, `rounds`).
- The helper returns those numbers with the chat list (`stats` on `GET /scan`; helper version 5, so Settings offers Update helper). Connect adds them as whole numbers to the picker link and the picker shows a "Last read" line (`inbox/views._scan_details` accepts digits and three words only). Rejected: storing them in the database (schema change for a diagnostic); showing them in a toast (the page redirects at once).

## Files touched
`laptop/scan.py`, `laptop/helper.py`, `assets/js/laptop.js`, `inbox/views.py`, `templates/inbox/edit.html`, tests, docs.

## Verification (commands run + results)
- ruff clean; `laptop.test_scan` 8 OK (new: same-name chats in real Chromium); `inbox.tests.test_remove_new` OK (new: details line, odd values ignored). Full suite: see the hand-off message.
- Not verified: the real TikTok page. If the "Last read" line says the list "stopped growing", TikTok itself showed no more chats to the page.

## Follow-ups
- Use the numbers from the owner's next Connect to decide the next step.
