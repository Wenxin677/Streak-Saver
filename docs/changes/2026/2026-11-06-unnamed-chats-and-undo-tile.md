# Chats with no name or @name, and the Remove undo tile
- Date: 2026-11-06
- Type: fix
- Related: [laptop bot](../../architecture/components/laptop-bot.md), [inbox](../../architecture/components/inbox.md)

## Problem
1. A chat with no `@name` or profile link showed TikTok's placeholder ("This message type isn't supported. Download TikTok app to view this message.") as its name, because that text is the chat's last message and was read from the name place.
2. Pressing Remove on the Streaks picker put a full-width Undo bar between the tiles, leaving a gap in the grid and moving the tiles below.

## Approach
- The page reader (`READ_ROWS`) treats that placeholder like an activity line, so it looks for the real name elsewhere in the row.
- When no name can be read and there is no link or `@name` (placeholder text, or a blank name on a row with a picture), the chat is kept as "Unnamed chat" (second one "Unnamed chat#2", and so on, matched by picture when sending as other nameless chats are) instead of being dropped or named after the message. Helper version 15.
- The Undo bar now takes the removed tile's own grid cell, tile-sized, so nothing moves.
- Rejected: dropping these chats (the owner may have a streak with them).

## Files touched
`inbox/adapters/selectors.py`, `laptop/scan.py`, `laptop/helper.py`, `assets/css/app.css`, `laptop/test_scan.py`.

## Not verified
- Against the real TikTok page: the actual markup of these rows is unknown, so the real name may still be missing and show as "Unnamed chat". The Undo tile was not looked at in a browser.
- Chats already stored under the placeholder text stay until removed; the next read adds them as "Unnamed chat".
