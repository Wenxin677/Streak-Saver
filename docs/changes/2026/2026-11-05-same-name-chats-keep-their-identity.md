# Same-name chats keep their identity during a send
- Date: 2026-11-05
- Type: fix
- Related: [send misses fewer chats](2026-11-05-send-misses-fewer-chats.md)

## Problem
Chats with the same name and no profile link are keyed `name`, `name#2` by their order on the page. A chat that was sent to moves to the top, so the numbers change under the rest. With the retry and second pass added earlier, a retry for `Ann` could then click the other Ann, send to her twice, and log the first one as sent. (The earlier note said Connect numbers across the whole list; that was wrong: Connect numbers from the rows on the page at each read, the same as the send. They agree until the order changes.)

## Approach (and alternatives rejected)
- `wanted_on_screen` remembers the profile picture of each name-only chat the first time its key is seen in the run, and finds the chat by that picture afterwards. Chats sharing a picture (or with none) are still told apart by order, as before.
- Rejected: changing the stored keys to include the picture, which would need a data migration and re-running Connect; and shifting the numbers by hand after each send, which assumes where TikTok moves the row.
- Helper version 11. The site and its API are unchanged.

## Files touched
`laptop/sender.py`, `laptop/test_sender.py`, `laptop/helper.py` (version), docs.

## Verification (commands run + results)
- `DEBUG=1 uv run --group laptop python manage.py test laptop inbox streaks`: 362 OK; ruff check and format clean. The new test (retry after the order changed: clicks a, b, a) fails without the change; a no-pictures case keeps the order rule.
- Not verified: the real TikTok page (whether same-name chats have different picture links, whether a sent chat moves to the top).

## Follow-ups
- Update the helper from Settings. If two same-name chats still get mixed up, note whether their pictures differ.
