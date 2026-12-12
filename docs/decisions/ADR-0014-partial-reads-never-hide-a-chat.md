# ADR-0014: Partial reads never hide a chat
- Status: accepted
- Date: 2026-12-12
- Relates to: [ADR-0009](ADR-0009-connect-reads-chats-in-laptop-browser.md); plan [T02](../plans/chat-read-speed/T02-partial-read-server.md)

## Context
A quick read (planned, T03) stops before the end of the chat list. The import treats every chat a read did not list as gone: it counts a miss, hides chats, and offers rename suggestions. For a read that stopped early that is wrong, so the server must be told the read is partial.

## Decision
- `POST /inbox/import/` accepts an optional JSON boolean `partial` (`inbox/views.py::import_chat_list`). Missing or `false` is a full read, exactly as before, so an older helper and page keep working. Anything that is not a boolean (`1`, `"true"`, `null`) gets 400 `{"error": "partial must be true or false."}` and nothing is saved.
- A partial import (`inbox/services.py::import_chats`, `_store`, both with `partial=False` by default) skips `_drop_missing` (no `missed_reads` change, no hide, no streak set to 0) and skips `hide_non_chats`.
- It makes no new rename suggestion: `suggest_renames(account, now, [])` runs, so only the existing clearing line runs. Cost: a non-streak chat renamed below a quick read's stop gets no "Same person?" card until a full read.
- Places: listed chats get `position` 0..n-1 as before. Every visible chat not listed gets `position + len(chats)`, so it stays behind the listed ones in its old order.
- `checked_at` and `connected_at` are still set (a partial read is a read). A listed chat hidden by misses (`missed_reads > 0`) is still restored; an owner-removed chat stays hidden.
- No migration (nothing new is stored). No helper change and no `HELPER_VERSION` bump: an update notice with nothing new in it would only confuse owners.
- Nothing sends `partial` yet; that is T03.

## Alternatives considered
- A new endpoint: not needed, one optional field does it.
- Storing the read kind on the account: rejected to avoid a schema change.

## Consequences (good and bad)
- Good: a quick read cannot hide a chat or cost a streak; a full read behaves as today.
- Bad: the rename-suggestion cost above.
- Risk for T03's reviewer: `services.not_found_candidates` reads `seen_at < account.checked_at` as "the latest read did not list it". After a partial read that is true of every unlisted chat, so it is only safe for streak chats, which a quick read must always list.
- Unverified against the real site: no partial read has been sent.
