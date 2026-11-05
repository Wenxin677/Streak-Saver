# Read chat names, not last messages; wait for rows to load
- Date: 2026-11-05
- Type: fix
- Related: [read rows without labels](2026-11-01-read-rows-without-labels.md)

## Problem
Some chats came back named with their last message (a lone flame emoji), with a default picture. The scan read rows the moment they appeared, and TikTok draws a row's last message before its name and picture. The first read of a row was kept for good.

## Approach (and alternatives rejected)
- `READ_ROWS` returns `ready`: true once the row's own name label has text that is not an activity line or the last message.
- `read_chats` reads through `_read_settled`: while any row on screen is not ready it waits 1 s and reads again, up to 8 times. If rows never become ready (a name label this file does not know) it stops waiting for the rest of the scan, so an unknown page costs one delay, not one per scroll.
- The name fallback now takes the first visible line of the row (`innerText`), which on TikTok's page is the name above the last message, before trying leaf elements.
- Scroll wait raised from 1.5 s to 2.5 s per round. Rejected: reading faster or in one pass.
- `HELPER_VERSION` 7, so Settings asks for the helper update (it ships `scan.py`).

## Files touched
`inbox/adapters/selectors.py`, `laptop/scan.py`, `laptop/helper.py`, `laptop/test_scan.py`, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test laptop inbox`: 305 OK (new: late-loading name, first-line name with an unknown label).
- Not verified: the real TikTok page. Chats already stored with a wrong name are corrected only by reading again after updating the helper.

## Follow-ups
- If names are still wrong, run Connect and share how the row looks in the page's HTML.
