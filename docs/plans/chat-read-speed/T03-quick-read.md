# T03: Quick read on site open

- Status: planned, not started
- Depends on: T02 merged ([README.md](README.md))
- Branch: `feat/quick-read`

## 1. Goal and out of scope
The automatic read on site open may read only the top of the chat list: it stops once about 10 chats in a row match what is stored and every streak chat has been seen, and posts the import with `partial: true` (T02). Anything odd turns it into a full read in the same window. Connect, Read chats, Read now, an account switch, the first read of a local day and a last full read over 3 days old always read in full.

Out of scope: the compare check (T04), the warm window (T05 on), any change to the full read's waits.

## 2. Decisions made (do not reopen)
- **How the helper gets the known chats.** New site endpoint `GET /inbox/read-plan/?account=<pk>` returns `{"plan": {"top": [...], "streaks": [...]}}` or `{"plan": null}`. The page passes the plan to the helper in the existing `POST /scan` body as `"known": plan, "quick": true`. Reason: the helper never calls the site; the only helper API change is two optional body fields and a larger body cap for `/scan`.
- `top`: the account's visible chats (`removed=False`) in stored order (`order_by("position", "pk")`), at most 50 (`QUICK_TOP`), each `{"handle", "name", "preview"}` exactly as stored. `streaks`: the handles of every visible chat with `streak_days > 0`. More than 200 streak chats (`QUICK_STREAKS`, same as `sender.MAX_HANDLES`), no visible chat, or an account not linked: `plan` is `null` and the read is full.
- **Stop rule** (pure function `scan.quick_verdict`): a run is 10 (`QUICK_RUN`) read chats in a row that match `top` entries in a row (read chat i+1 matches the `top` entry right after the one read chat i matched). Match = same handle, same name, same preview after the import's own clean-up (`.strip()[:200]`, name falls back to the handle, preview `.strip()[:300]`). Stop when a run has been seen and every `streaks` handle has been read. Reason: TikTok moves a chat with new activity to the top, so 10 unchanged chats in their stored order mean the rest below is unchanged (unverified against the real site).
- **Oddities** switch the read to a full read in the same window (no second window): `unreadable` (a round skipped a row, names never settled, or a read chat key holds `#` or is `scan.UNNAMED`), `far_off` (50 chats read, `QUICK_MAX_AHEAD + QUICK_RUN` with `QUICK_MAX_AHEAD = 40`, and no run yet: "count far off"), `top_missing` (when the run forms, a `top` entry stored above the run's first entry was not read).
- `stats.partial` is true only when the stop rule ended the read (`stop == "quick"`). A quick read that reached the list end or fell back is a full read and is posted as one.
- **Schedule** (in `autoread.js`, this browser's `localStorage`): quick only for the automatic on-open read, only when all hold: helper `version >= QUICK_HELPER` (this task's `HELPER_VERSION`), `nyroFullReadAt<account>` is set, falls on today's local date and is under 3 days old, and `nyroReadAccount` equals this account. Anything missing means full. `nyroReadNow()` (Read now, the chat-not-found pop-up) is always full. Reason: fails toward the full read; no schema change.
- `HELPER_VERSION` goes up by one from main's value.

## 3. Steps in order
1. `laptop/scan.py`: constants `QUICK_TOP = 50`, `QUICK_STREAKS = 200`, `QUICK_RUN = 10`, `QUICK_MAX_AHEAD = 40`; new `clean_known(value)` and `quick_verdict(chats, known)` (section 4).
2. `laptop/scan.py`, `read_chats(page, sel, ids=None, found=None, known=None, quick=False)`: `quick` is on only when `known` is given. After the `found` call and the `MAX_CHATS` check of each round, while still quick: an oddity from this round's `skipped`/`patient` or from `quick_verdict(chats_from_rows(list(seen.values())), known)` sets `fallback` and turns quick off; `"stop"` sets `stop = "quick"` and breaks. Add `mode` (`"quick"` when a quick read was asked and did not fall back, else `"full"`), `partial` (`stop == "quick"`) and `fallback` (`""` or the oddity) to `LAST_STATS`.
3. `laptop/scan.py`: `scan(...)` and `_scan_once(...)` take `known=None, quick=False` and pass them to `read_chats` as keywords.
4. `laptop/helper.py`: `MAX_SCAN_BODY = 128 * 1024` used by `_start_scan` instead of `MAX_BODY` (`/run` keeps 32 KB). Parse `known` with `scan.clean_known` and `quick` (bool); pass both through `_scan_work` (added to `extra` only when given) and `real_scanner`. Copy `mode`, `partial`, `fallback` into `stats` (bool / one of the known words only). Bump `HELPER_VERSION`.
5. `inbox/services.py`: `quick_read_plan(account)`. `inbox/views.py`: `read_plan(request)`. `inbox/urls.py`: `path("read-plan/", views.read_plan, name="read_plan")`. `templates/base.html` `#autoread`: `data-plan="{% url 'inbox:read_plan' %}"`.
6. `assets/js/autoread.js`: `QUICK_HELPER`, `wantsQuick()`, `begin(s, onOpen)`, `save(chats, me, stats)` (section 4). The on-open call at the bottom passes `onOpen = true`; `nyroReadNow` passes nothing.
7. `assets/js/laptop.js`, `sendChats`: on a successful import write `nyroFullReadAt<ACCOUNT>` and `nyroReadAccount` (Connect and Read chats are full reads). Same key names as `autoread.js`.
8. Tests, then docs.

## 4. Interfaces
- `scan.clean_known(value) -> dict | None`: `None` for `None`; a clean dict `{"top": [...], "streaks": [...]}` for a valid value; raises `ValueError` otherwise (the helper answers 400). Valid: a dict; `top` a list of at most `QUICK_TOP` dicts whose `handle` is a 1 to 200 character string, `name` at most 200, `preview` at most 300 (strings); `streaks` a list of at most `QUICK_STREAKS` strings of 1 to 200 characters. Repeated handles keep the first. Other keys are ignored.
- `scan.quick_verdict(chats, known) -> str`: `chats` in read order as `chats_from_rows` returns them. Returns `"go"`, `"stop"`, `"unreadable"`, `"far_off"` or `"top_missing"`. Pure; no page access.
- `POST /scan` body (helper): adds optional `known` (object) and `quick` (bool). 400 texts: `"known was not understood."`, `"quick must be true or false."`, `"quick needs the known chats."`; 400 `"Send a small JSON body."` over 128 KB. Token, `Origin`, loopback `Host` and 409 rules unchanged. `known` is never logged or echoed.
- `GET /scan` `stats`: adds `mode` (`"quick"`/`"full"`), `partial` (bool), `fallback` (`""`, `"unreadable"`, `"far_off"`, `"top_missing"`); `stop` may be `"quick"`.
- `services.quick_read_plan(account) -> dict | None` as in Decisions.
- `views.read_plan`: `@require_GET`, `@login_required`, `@never_cache` (`django.views.decorators.cache`). `account` from the query: digits only, else the active account; resolved with `services.account_named_in(request, {"account": int(...)})` (another owner's pk falls back). Reply `JsonResponse({"plan": ...})`.
- `autoread.js`: `wantsQuick()` reads `nyroFullReadAt` + ACCOUNT and `nyroReadAccount` with `get`. `begin(s, onOpen)`: when `onOpen && (s.version || 0) >= QUICK_HELPER && wantsQuick()`, fetch `root.dataset.plan + "?account=" + ACCOUNT` (same-origin, 4 s abort); with an object `plan` whose body (`new Blob([JSON.stringify(body)]).size`) is at most 120000 bytes, add `known` and `quick: true`; any failure keeps today's full body. `save` posts `partial: stats.partial === true`; on `r.ok` writes `nyroReadAccount`, and `nyroFullReadAt` only when not partial. The quick toast: "Your TikTok chats were refreshed (quick read)."; `importRead(d)` passes `d.stats`.

## 5. Invariants and edge cases
- Without `known`/`quick` the helper reads exactly as today (older site); an older helper never gets `known` (version gate; an older helper would answer 400 to a body over 32 KB).
- A quick read never posts `partial: true` unless the helper said so; a quick read never hides a chat (T02).
- A streak chat is always read before a quick read stops.
- `top` with fewer than 10 entries never stops early.
- `scan()` with `reopen_to_sign_in` passes `known`/`quick` to both tries.
- A resumed read (`resume`, another tab) posts `partial` from that read's own `stats`.
- `localStorage` may throw: missing values mean full.

## 6. Tests to write (by behavior)
`laptop/test_scan.py`: `test_quick_verdict_stops_after_ten_matching_chats_in_a_row`; `..._waits_for_every_streak_chat`; `..._a_changed_name_or_preview_breaks_the_run`; `..._chats_out_of_stored_order_break_the_run`; `..._is_far_off_after_fifty_chats_without_a_run`; `..._reports_a_missing_top_chat`; `..._a_same_name_or_unnamed_chat_is_unreadable`; `..._never_stops_with_fewer_than_ten_known_chats`; `test_clean_known_refuses_bad_shapes_and_sizes`; `test_a_quick_read_stops_early_on_a_long_list` (`_page_run` with `LAZY_PAGE`, `top` = `@user0`..`@user49` as stored; fewer than 230 chats, `stop == "quick"`, `partial` true); `test_an_unreadable_row_turns_a_quick_read_into_a_full_read` (`SAME_NAME_PAGE`; `mode == "full"`, `fallback == "unreadable"`, `partial` false); `test_a_read_without_known_is_a_full_read`. In `ReopenToSignInTests`, let the `read_chats` stand-in accept `**_`.

`laptop/test_helper_scan.py` (`FakeScan.__call__` gains `known=None, quick=False` and records them): `test_a_quick_scan_passes_the_known_chats`; `test_quick_without_known_is_refused`; `test_bad_known_never_starts_a_scan`; `test_a_scan_body_up_to_128_kb_is_accepted_and_larger_refused`; `test_a_run_body_is_still_capped_at_32_kb`; `test_scan_stats_have_mode_partial_and_fallback`; rename `test_status_version_is_<main>`.

New `inbox/tests/test_read_plan.py`: `test_the_plan_lists_the_top_fifty_in_stored_order`; `..._lists_every_streak_handle`; `..._is_null_with_more_than_200_streak_chats`; `..._is_null_before_the_first_read`; `..._never_shows_another_owners_chats`; `..._needs_login_and_get`.

`inbox/tests/test_autoread_progress.py`: `PAGE` gets `data-plan="/inbox/read-plan/"`; `FAKE_FETCH` answers a URL holding `/read-plan/` with `cfg.plan` (default `{"plan": null}`). New `inbox/tests/test_quick_read_page.py` (reuses `run`, `tick`, `done`, `calls`): `test_the_first_read_is_full`; `test_a_full_read_earlier_today_makes_the_open_read_quick`; `test_a_full_read_yesterday_makes_it_full`; `test_another_account_last_makes_it_full`; `test_an_old_helper_gets_a_full_read`; `test_read_now_is_always_full`; `test_a_failed_or_too_large_plan_gives_a_full_read`; `test_partial_is_posted_only_when_the_helper_says_so`; `test_only_a_full_import_moves_the_full_read_clock`.

## 7. Do-not list
- No new helper endpoint; no change to `MAX_BODY` for `/run`; no change to full-read waits or stop rules.
- No model field, no migration, no server-side schedule.
- Do not make Connect, Read chats or Read now quick. Do not post `partial: true` from `laptop.js`.
- No chat name, handle or preview in helper output or logs. No new dependency, no CI change, no unrelated refactor.

## 8. Acceptance criteria
- `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`: clean.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run`: "No changes detected".
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all pass, real output pasted (Chromium skips reported).
- `grep -n "HELPER_VERSION =" laptop/helper.py` is main's value + 1, and `QUICK_HELPER` in `assets/js/autoread.js` equals it.
- The security engineer reviews the `/scan` body change and the read-plan endpoint.

## 9. Docs in the same PR
- ADR (next free number): "Quick read on site open" (the plan endpoint, the `/scan` fields and cap, the stop rule, the oddities, the schedule, the skew rule).
- Change note `docs/changes/2026/<PR date>-quick-read.md`; `docs/INDEX.md`; `docs/architecture/components/laptop-bot.md` ("Auto-read when the site opens" and the `/scan` fields); `docs/architecture/components/inbox.md` (the read-plan endpoint); `docs/testing/strategy.md`. Write "Unverified against the real site" for the stop rule.
