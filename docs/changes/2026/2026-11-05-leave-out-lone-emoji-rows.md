# Leave out rows named by a lone emoji
- Date: 2026-11-05
- Type: fix
- Related: [Leave out rows that are not chats](2026-11-04-leave-out-non-chat-rows.md)

## Problem
The chat list showed many rows named only "🔥", "😭😭" or "👍👍", each with a "New" badge and a blue default picture. They are last messages read as names, not chats.

## Approach (and alternatives rejected)
- `not_a_chat` (`laptop/scan.py` and `inbox/services.py`): a row with no profile link and no @name whose name has no letter or digit is left out of the read and the import. Rows of this kind stored earlier (including keys like `🔥#2`) are set `removed` (hidden, not deleted) when the page opens or on the next read.
- `HELPER_VERSION` 10, so Settings asks for the helper update (it ships `scan.py`).
- Accepted cost: a group chat with no link whose name is only emoji is also left out.
- Rejected: deleting the rows. Hiding is undoable.

## Files touched
`laptop/scan.py`, `laptop/helper.py`, `inbox/services.py`, tests, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test laptop.test_scan inbox.tests.test_remove_new`: OK; ruff clean. The earlier full run had one failure, a wrong expectation in the new scan test, since fixed.
- Not verified against the real TikTok page.
