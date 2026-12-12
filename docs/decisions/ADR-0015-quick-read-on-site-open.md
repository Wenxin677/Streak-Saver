# ADR-0015: Quick read on site open
- Status: accepted
- Date: 2026-12-12
- Relates to: [ADR-0014](ADR-0014-partial-reads-never-hide-a-chat.md), [ADR-0009](ADR-0009-connect-reads-chats-in-laptop-browser.md); plan [T03](../plans/chat-read-speed/T03-quick-read.md)

## Context
The automatic read on site open scrolls the whole chat list. Most of the time only the top changed: TikTok moves a chat with new activity to the top. The server can already take a partial read (ADR-0014). The helper never calls the site, so it has to be handed what the site stores.

## Decision
- **Plan endpoint.** `GET /inbox/read-plan/?account=<pk>` (`inbox/views.py::read_plan`: `@require_GET`, `@login_required`, `@never_cache`) returns `{"plan": {"top": [...], "streaks": [...]}}` or `{"plan": null}`. `account` is digits only, else the active account; another owner's pk falls back to the active account (`services.account_named_in`). `services.quick_read_plan` builds it:
  - `top`: up to 50 (`QUICK_TOP`) visible chats (`removed=False`) in stored order (`position`, `pk`), each `{"handle", "name", "preview"}` as stored.
  - `streaks`: the handles of every visible chat with `streak_days > 0`.
  - `null` (read in full) when the account is not linked, has no visible chat, or has more than 200 (`QUICK_STREAKS`) streak chats.
- **`POST /scan` fields.** The page adds optional `known` (the plan) and `quick: true` to the existing body. `scan.clean_known` checks the shape (at most 50 `top` entries, at most 200 `streaks`; handle 1 to 200 characters, name at most 200, preview at most 300; repeated handles keep the first). 400 texts: `known was not understood.`, `quick must be true or false.`, `quick needs the known chats.`. `/scan` accepts a body up to 128 KB (`MAX_SCAN_BODY`); `/run` keeps 32 KB. Over the cap: 400 `Send a small JSON body.` `known` is never logged or echoed. Token, `Origin`, `Host` and 409 rules are unchanged. No new helper endpoint.
- **Stop rule** (`scan.quick_verdict`, pure). A run is 10 (`QUICK_RUN`) read chats in a row that match `top` entries in a row, in stored order. A match is the same handle, name and preview after the import's own clean-up (strip, cut to 200 for the name with the handle as fallback, 300 for the preview). The read stops when a run has been seen and every `streaks` handle has been read. With fewer than 10 `top` entries it never stops early. Reason: 10 unchanged chats in stored order mean the rest below is unchanged. Unverified against the real site.
- **Oddities.** Any of these turns the read into a full read in the same window (no second window) and is reported in `stats.fallback`:
  - `unreadable`: a round skipped a row, names never settled, or a read chat key holds `#` or is `scan.UNNAMED`.
  - `far_off`: 50 chats read (`QUICK_MAX_AHEAD` 40 + `QUICK_RUN`) and no run yet.
  - `top_missing`: when the run forms, a `top` entry stored above the run's first entry was not read.
- **Stats.** `GET /scan` `stats` gains `mode` (`quick` or `full`), `partial` (true only when the stop rule ended the read) and `fallback` (`""` or one of the words above); `stop` may be `quick`. The helper copies only a valid `mode`, a boolean `partial` and a known `fallback`. A quick read that fell back or reached the list end is a full read and is posted as one.
- **Schedule** (`assets/js/autoread.js`, this browser's `localStorage`). Only the automatic on-open read may be quick, and only when all hold: the helper `version` is at least `QUICK_HELPER` (30), `nyroFullReadAt<account>` is today (local date) and under 3 days old, and `nyroReadAccount` is this account. Anything missing or unreadable means full. Connect, Read chats (`assets/js/laptop.js`) and a full on-open read write both keys; a partial read writes only `nyroReadAccount`. `nyroReadNow()` is always full. If the owner presses Connect or Read chats while a quick read is running, `laptop.js` takes that read over, sees `stats.partial === true`, imports nothing, writes neither key and tells the owner to press the button again for a full read (it never posts `partial: true` itself). The page asks for the plan with a 4 second abort; a failed plan, or a body over 120000 bytes, keeps today's full body. `save` posts `partial: stats.partial === true`; the toast says "(quick read)".
- **Skew rule.** An older helper never gets `known` (the `QUICK_HELPER` version gate), so it never meets a body over 32 KB. A newer helper with an older site gets no `known` and reads exactly as before. `HELPER_VERSION` is 30.
- No model field, no migration, no server-side schedule.

## Alternatives considered
- The helper calls the site for the plan: rejected, the helper never calls the site.
- A new helper endpoint for the plan: rejected, two optional body fields do it.
- A schedule stored on the account: rejected, it needs a schema change; `localStorage` fails toward a full read.
- A second window for the full read after a fallback: rejected, the same window keeps scrolling.

## Consequences (good and bad)
- Good: the open-time read can end after the top of the list; a quick read never hides a chat or counts a miss (ADR-0014); any oddity falls back to a full read.
- Good: nothing new is stored and an older helper or site keeps working.
- Bad: the helper's `/scan` body cap is 4 times larger (128 KB, still token, `Origin` and `Host` guarded).
- Bad: a non-streak chat renamed below the stop point gets no "Same person?" card until a full read (ADR-0014).
- Risk: a change below a run of 10 unchanged chats is not seen until the next full read (first read of a local day, or one over 3 days old).
- Unverified against the real site: the stop rule, the match after clean-up and the `far_off` count have not been run on TikTok.
