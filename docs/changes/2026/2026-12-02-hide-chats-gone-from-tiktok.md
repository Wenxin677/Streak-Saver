# Hide chats that TikTok no longer lists
- Date: 2026-12-02
- Type: feat
- Related: [inbox component](../../architecture/components/inbox.md), [stale streaks](2026-10-31-stale-streaks.md)

## Problem
- A chat a read no longer lists (an old @name after the contact renamed, a deleted chat) stayed in the app for good, with no way to tell it from a live one.

## Approach (and alternatives rejected)
- Migration `inbox/0011_conversation_missed_reads` (owner approved) adds `Conversation.missed_reads`, the number of non-empty reads in a row that did not list the chat. `_store` counts a miss for every visible chat the read did not list and resets listed chats to 0 (`_drop_missing`).
- A chat with no streak is hidden on its first miss. A chat with a streak (badge or typed in) is hidden on its second miss in a row, so one bad read cannot drop a streak. A hidden chat is `removed=True`, no streak, not new, no "not found" notice; the row stays.
- A non-manual streak chat still goes to 0 days on its first miss, as before.
- A chat that a visible chat points to with `rename_of` is not hidden, so the "Same person?" card keeps its older chat. `suggest_renames` runs before the hiding for the same reason.
- A hidden chat with `missed_reads > 0` is restored when a read lists it again. An owner-removed chat has `missed_reads = 0` (set in `remove_chat`) and is never restored by a read.
- An empty read changes nothing. Other accounts are never touched.
- Rejected: deleting the rows (history and send log hang off them); a time-based rule (reads are not on a fixed schedule).

## Files touched
- `inbox/models.py`, `inbox/migrations/0011_conversation_missed_reads.py`: the field.
- `inbox/services.py`: `_drop_missing`, `_store`, `remove_chat`.
- Tests: new `inbox/tests/test_gone_chats.py`; updated tests whose behaviour changed (listed in the report).
- Docs: the inbox component file, `docs/INDEX.md`.

## Verification
- See the report for the command results.

## Not verified
- A real TikTok read (whether a renamed contact really disappears from the list the helper reads).

## Follow-ups
- None.
