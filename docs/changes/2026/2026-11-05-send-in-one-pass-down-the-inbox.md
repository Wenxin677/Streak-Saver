# Send now reads the inbox once, top to bottom
- Date: 2026-11-05
- Type: change
- Related: [send now finds chats](2026-11-05-send-now-finds-chats.md)

## Problem
Send now went through the streak list in order and, for every chat, scrolled the whole inbox from the top until it found that chat. A list of N chats meant N searches, which was very slow.

## Approach (and alternatives rejected)
- The streak list is now only a set of keys to match. `sender.sweep` goes down the inbox once: it reads the rows on screen, sends to the first row whose key is in the list, reads again from the same place (a sent chat may move to the top), and otherwise scrolls a step. It ends as soon as the list is empty, at the end of the inbox (4 scrolls showing the same last row, or 200 scrolls), on Stop, or after 5 failures in a row.
- If chats are still missing after a pass that sent something, one more pass runs (`MAX_PASSES = 2`), because sending can shift rows. Chats never met are reported as failed; chats not tried because the run stopped stay unmarked.
- Keys are worked out as before (`scan._snapshot_indexed`). Rejected: keeping the per-chat search and only making it faster, which still repeats the scroll N times.
- Removed `find_in_list`, `open_chat` and `FIND_SECONDS`; `handle_chat` now looks only at rows on screen. Helper version 9, so Check helper offers the update. The site and its API are unchanged.

## Files touched
`laptop/sender.py`, `laptop/test_sender.py`, `laptop/helper.py` (version), docs.

## Verification (commands run + results)
- `DEBUG=1 python manage.py test laptop inbox streaks`: 354 OK. New Chromium tests: chats sent in inbox order in one pass (one scroll to top), no scrolling once the list is done, same-name chat, missing chat fails while others send, Stop leaves the rest unmarked, 5 failures in a row end the run. ruff check and format clean.
- Not verified: the real TikTok page (whether rows reorder after a send, and whether the list keeps its scroll position when a chat opens).

## Follow-ups
- Update the helper from Settings, then try Send now. If a chat is skipped, note whether the inbox reordered.
