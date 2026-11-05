# Send now finds the chat it was given, and scrolls down gently
- Date: 2026-11-05
- Type: fix
- Related: [tiktok order and harder scroll](2026-11-04-tiktok-order-and-harder-scroll.md)

## Problem
Pressing Send now did nothing and the laptop's TikTok window jumped to the bottom of the chat list. The sender looked for a chat by comparing the handle with the row's visible name, @name or profile link. Connect stores a different key when the name was read from the row's text, or when two chats share a name (`name#2`), so those chats were never found. Each failed search then jumped to the end of the list on every scroll, skipping rows in a list that drops rows out of view, and five failures in a row ended the run.

## Approach (and alternatives rejected)
- `sender.find_row` now works out each row's key with the same code Connect uses (`scan._snapshot_indexed`: profile link, else @name, else name, with `#2` for repeats) and clicks the row with the stored key. Rejected: widening the old name comparison, which could not tell same-named chats apart.
- The search starts at the top (streak chats are mostly there) and moves down about four fifths of the visible list per step (`sender.scroll_step`) instead of jumping to the end; up to 200 steps, still capped at 45 seconds per chat.
- Helper version 7, so Check helper offers the update.

## Files touched
`laptop/sender.py`, `laptop/scan.py`, `laptop/helper.py`, `laptop/test_sender.py`, docs.

## Verification (commands run + results)
- `laptop.test_sender` and `laptop.test_scan`: 32 OK in Chromium. The four new tests (name read from row text, same-name chat, chat far down, missing chat) fail on the old code (two of them) and pass now. ruff check and format clean.
- Not verified: the real TikTok page. Whether the click opens the chat and the send goes through there is still unconfirmed.

## Follow-ups
- Update the helper from Settings (Check helper, then Update), then try Send now. If it still fails, note the failed chat's name and whether the window stays at the top.
