# Leave out rows that are not chats
- Date: 2026-11-04
- Type: fix
- Related: [Streak button and chat names](2026-11-04-streak-button-and-chat-names.md)

## Problem
The chat list showed many rows named "You shared a video" or "sent a sticker". They have no profile link or @name: they are notification or stray message rows, not chats.

## Approach (and alternatives rejected)
- `laptop/scan.py` `not_a_chat`: a row with no profile link and no @name whose text is an activity line is left out of the read (and the "rows seen" numbers). `inbox/services.py` `not_a_chat` repeats the check on import, so an old helper cannot bring them back; a read made only of such rows is refused. Rows of this kind stored by an earlier read are set `removed` (hidden, not deleted) on the next read.
- Rejected: keeping only rows that have a profile link. Group chats have none, so they would be lost.

## Files touched
`laptop/scan.py`, `inbox/services.py`, tests, docs.

## Verification (commands run + results)
- ruff clean; `inbox.tests.test_remove_new`, `test_import`, `test_services`, `laptop.test_scan`: 66 OK.
- Not verified against the real TikTok page. If another kind of non-chat row shows up, its text is needed to extend the check.
