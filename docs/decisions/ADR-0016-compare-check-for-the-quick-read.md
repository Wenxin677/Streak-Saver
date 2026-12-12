# ADR-0016: Compare check for the quick read
- Status: accepted
- Date: 2026-12-12
- Relates to: [ADR-0015](ADR-0015-quick-read-on-site-open.md), [ADR-0014](ADR-0014-partial-reads-never-hide-a-chat.md); plan [T04](../plans/chat-read-speed/T04-compare-check.md)

## Context
The quick read (ADR-0015) stops after 10 unchanged chats in a row. Its stop rule is a guess about how TikTok orders chats. After a full read the owner needs a way to see whether the rule would have missed anything, without the check changing or hiding a chat.

## Decision
- **Split of work.** The helper finds where a quick read would have stopped, with the same `scan.quick_verdict` (one copy of the rule). The server counts the misses, because only it has every stored chat and its own matching (`_match`: TikTok number first, then handle). The helper only gets the top 50 chats and the streak handles, so it cannot tell a new chat from an old one further down.
- **Stop point.** `scan.quick_stop_at(chats, known)` (pure): the smallest `n` for which `quick_verdict(chats[:n], known)` is `"stop"`; `None` when a shorter prefix gives an oddity first or no prefix stops. `scan.read_chats` sets `LAST_STATS["quick_stop_at"]` when it was given `known` and the read was not a quick one that stopped; it is `None` also when a round skipped a row or names never settled. A read without `known` and a partial read set nothing. `GET /scan` `stats.quick_stop_at` is an int from 0 to `scan.MAX_CHATS` or `null`; the helper copies nothing else (`HelperCore._scan_work`).
- **What counts as missed** (`services._store`, among chats from the stop point down): (a) a chat matched to a stored chat that had `streak_days > 0` before this read (a moved streak chat), and (b) a chat first created by this read that `suggest_renames` points at (`rename_of`) a streak chat (new or renamed). By the ADR-0015 rule both should be 0; a non-zero number means the rule missed something and the owner should know.
- **Import.** `POST /inbox/import/` takes an optional `compare_at` (raw list index). Used only when it is an `int` (not a boolean) from 0 to `services.MAX_IMPORT` and `partial` is false; anything else is ignored and never a 400, so a diagnostic cannot cost a saved read. `views.import_chat_list` passes `quick_check = {"from": compare_at}` to `services.import_chats`, which turns the index into one among the chats it kept (not the ones dropped as non-chats; past the end means 0). The reply gains `quick_miss` only when the compare ran. `_store` counts before `_drop_missing`; what is stored is the same as without the compare.
- **Every full read sends `known`.** Connect, Read chats (`laptop.js` `scanBody()`, which asks `GET /status` first), Read now and full on-open reads (`autoread.js`, `quick` left out) send the plan when the helper `version` is at least `QUICK_HELPER` (30). Same 4 second abort and 120000-byte limit as ADR-0015; any failure sends today's body.
- **Where the number lives: this browser's `localStorage`**, key `nyroQuickCheck<account>`, JSON `{"missed": int or null, "at": epoch ms}`. `null` means a quick read would not have stopped early. Written after a full read's import (`laptop.js` `sendChats`, `autoread.js` `save`); a quick read does not touch it. Settings shows one line (`laptop.js` `showQuickCheck`, `#quick-check`, `textContent` only): "Quick read check, last full read N ago: N streak chats would have been missed." or "...: a quick read would have read the whole list." Hidden when the key is missing or unreadable. Only counts, never a name or handle.
- **Declined schema option (owner decision, not taken).** `TikTokAccount.quick_missed` (`PositiveSmallIntegerField(null=True)`) and `quick_checked_at` (`DateTimeField(null=True)`) with migration `inbox/0012_tiktokaccount_quick_check` would show the number from any browser. It is a schema change and was not approved; nothing was built.
- `HELPER_VERSION` is 31. Skew: an older helper sends no `quick_stop_at`, so no `compare_at` and the line stays as it was; an older site gives no `known`, so the read is unchanged.

## Alternatives considered
- The helper counts the misses: rejected, it lacks the stored chats and the server's matching.
- Copy the stop rule into `inbox/`: rejected, two copies would drift; the server counts from the index it is given.
- Store the count on the account: declined for now, it needs a migration.
- An automatic fallback or schedule change from the count: out of scope; the check only reports.

## Consequences (good and bad)
- Good: the owner sees whether the stop rule loses anything, with nothing hidden or changed.
- Good: no schema change; older helper or site keeps working.
- Bad: the count is per browser; another browser or cleared storage shows nothing until the next full read.
- Bad: every full read now sends `known` (up to 120000 bytes to the helper) and Connect and Read chats make one more `GET /status` and `GET /inbox/read-plan/` call.
- Unverified against the real site: whether the count is ever non-zero on TikTok, and the stop rule it checks.
