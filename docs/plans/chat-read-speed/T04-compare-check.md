# T04: Compare check after every full read

- Status: planned, not started
- Depends on: T03 merged ([README.md](README.md))
- Branch: `feat/quick-read-compare-check`

## 1. Goal and out of scope
After every full read, work out how many streak chats a quick read (T03) would have missed (new, renamed or moved streak chats below where it would have stopped) and show that count on the Settings page next to the read times (T01). It changes nothing, hides nothing and never switches reads on or off.

Out of scope: any automatic fallback or change to the T03 schedule, any change to what an import stores, the warm window (T05 on).

## 2. Decisions made (do not reopen)
- **Split of work.** The helper finds where a quick read would have stopped, using T03's own `scan.quick_verdict` (one copy of the rule). The server counts the misses, because only it has every stored chat and its own matching (`_match`: TikTok number first, then handle). Reason: the helper only gets the top 50 chats and the streak handles, so it cannot tell a new chat from an old one further down.
- **Stop point.** `scan.quick_stop_at(chats, known)`: the smallest `n` for which `quick_verdict(chats[:n], known)` is `"stop"`; `None` when a shorter prefix gives an oddity first, when no prefix stops, or when the read itself had an unreadable round. Set as `LAST_STATS["quick_stop_at"]` on every read that was given `known` and ended as a full read; a partial read never sets it.
- **What counts as missed.** Among the import's chats from the stop point down: (a) a chat matched to a stored chat that had a streak before this read ("moved": a streak chat below the stop), and (b) a chat first created by this read that `suggest_renames` points (`rename_of`) at a chat with a streak ("new or renamed"). By T03's rule both should be 0; a non-zero number means the rule missed something on the real site and the owner should be told.
- **Every full read sends `known`.** Connect, Read chats, Read now and full on-open reads pass the plan with `quick` left out (false), when the helper is at least T03's version (`QUICK_HELPER`; older helpers refuse bodies over 32 KB). No plan: no compare, the read is unchanged.
- **Where the number is stored: this browser's `localStorage`**, key `nyroQuickCheck<account>`, JSON `{"missed": int | null, "at": epoch ms}`. `null` means a quick read would not have stopped early (it would have read everything). Reason: the helper's stats are lost on restart and do not hold the server's count; no existing model field fits; a new field needs a migration. **Owner decision (not taken):** to see the number from any browser, add `TikTokAccount.quick_missed` (`PositiveSmallIntegerField(null=True)`) and `quick_checked_at` (`DateTimeField(null=True)`) with migration `inbox/0012_tiktokaccount_quick_check`. That is a schema change: stop and escalate, do not build it in this task.
- Import body field `compare_at` (int). An invalid value, or one sent with `partial: true`, is ignored, never a 400. Reason: a diagnostic must never cost the owner a saved read.
- `HELPER_VERSION` goes up by one from main's value.

## 3. Steps in order
1. `laptop/scan.py`: new `quick_stop_at(chats, known)`. In `read_chats`, when `known` was given and the read ends with `partial` false, set `LAST_STATS["quick_stop_at"]` (`None` also when any round skipped a row or names never settled).
2. `laptop/helper.py`, `_scan_work`: copy `quick_stop_at` into `stats` when it is an `int` from 0 to `scan.MAX_CHATS` or `None` (key present with `None`; absent when the reader did not set it). Bump `HELPER_VERSION`.
3. `inbox/services.py`: `import_chats(account, raw, changes=None, partial=False, quick_check=None)`; `_store(account, chats, changes=None, partial=False, quick_check=None)` (section 4).
4. `inbox/views.py`, `import_chat_list`: read `compare_at`; when it is an `int` (not `bool`) from 0 to `services.MAX_IMPORT` and `partial` is false, pass `quick_check = {"from": compare_at}` and add `"quick_miss": quick_check["missed"]` to the reply.
5. `templates/inbox/connection.html`: `data-plan="{% url 'inbox:read_plan' %}"` on `#helper`; `<p class="set-meta" id="quick-check" hidden></p>` right after `#read-times`.
6. `assets/js/laptop.js`: `QUICK_HELPER` (same value as in `autoread.js`); `scanBody()` becomes a promise that calls `GET /status` (as `profileOk` does; today `profileOk` only asks when `PROFILE` is set) and adds `known` from the plan when `version >= QUICK_HELPER` (same fetch, 4 s abort and 120000-byte limit as T03); `scanChats` waits for it before `POST /scan`, and any failure sends today's body; `sendChats` posts `compare_at` when `stats.quick_stop_at` is an int; on the reply writes `nyroQuickCheck<ACCOUNT>` (`missed` from `quick_miss`, or `null` when `stats` has `quick_stop_at: null`); new `showQuickCheck()` run on page load.
7. `assets/js/autoread.js`: full reads also send `known` (version gate as above); `save` posts `compare_at` and writes `nyroQuickCheck<ACCOUNT>` the same way. Quick reads send no `compare_at` and do not touch the key.
8. Tests, then docs.

## 4. Interfaces
- `scan.quick_stop_at(chats, known) -> int | None`. Pure. `chats` in read order (`chats_from_rows` output).
- `GET /scan` `stats.quick_stop_at`: int or `null`, only after a full read given `known`.
- `POST /inbox/import/` body: optional `compare_at` (int, raw list index). Reply: `quick_miss` (int) only when the compare ran. All other keys and errors unchanged.
- `services.import_chats(..., quick_check=None)`: `quick_check` is a dict the caller makes, `{"from": raw index}`. `import_chats` turns it into the index among the chats it kept (those it did not drop with `not_a_chat`) before calling `_store`, which sets `quick_check["missed"]` (int). The return value stays the chat count.
- In `_store`, per chat at `place >= from`: note `old.streak_days > 0` before the fields are overwritten (count it); note the pk of each chat created there; after `suggest_renames`, count those pks with `rename_of__streak_days__gt=0`. Before `_drop_missing` runs.
- `showQuickCheck()` (`laptop.js`), `textContent` only: "Quick read check, last full read N ago: 0 streak chats would have been missed." or "...: a quick read would have read the whole list." Hidden when the key is missing or unreadable.

## 5. Invariants and edge cases
- The import stores exactly what it stores today; only the count is added. `_drop_missing`, renames, positions untouched.
- `compare_at` past the end of the list gives `missed` 0. A `compare_at` with `partial: true`, a string, a float, `true` or a negative number: ignored, no `quick_miss`.
- A read with an unreadable round: `quick_stop_at` is `null` (a quick read would have fallen back).
- Older helper (no `quick_stop_at`): no `compare_at`, the key is not written, the line stays as it was.
- Older site with this helper: no `known`, no `quick_stop_at`, read unchanged.
- No chat name or handle in the helper's stats, logs or the Settings line; only counts.

## 6. Tests to write (by behavior)
`laptop/test_scan.py`: `test_quick_stop_at_is_where_a_quick_read_would_stop`; `test_quick_stop_at_is_none_when_an_oddity_comes_first`; `test_quick_stop_at_is_none_when_nothing_would_stop`; `test_a_full_read_given_known_records_the_stop_point` (`_page_run`, `LAZY_PAGE`); `test_a_partial_read_records_no_stop_point`.

`laptop/test_helper_scan.py`: `test_scan_stats_pass_the_stop_point`; `test_a_bad_stop_point_is_dropped`; rename `test_status_version_is_<main>`.

New `inbox/tests/test_quick_check.py` (`make_account`, `seed`, `chat` from `inbox/tests/helpers.py`; `import_chats` with `quick_check`): `test_no_streak_chat_below_the_stop_means_zero`; `test_a_streak_chat_below_the_stop_is_counted`; `test_a_new_chat_below_the_stop_pointing_at_a_streak_chat_is_counted`; `test_chats_above_the_stop_are_never_counted`; `test_dropped_non_chats_do_not_shift_the_stop_point`; `test_the_compare_changes_nothing_that_is_stored` (same rows as an import without it).

`inbox/tests/test_import.py`, `ImportViewTests`: `test_compare_at_returns_quick_miss`; `test_compare_at_is_ignored_on_a_partial_read`; `test_a_bad_compare_at_is_ignored_and_the_chats_are_saved`.

Browser tests: `inbox/tests/test_read_times.py` (T01): `test_settings_shows_the_quick_check_count`; `test_settings_says_when_a_quick_read_would_have_read_everything`; `test_no_quick_check_shows_nothing`. `inbox/tests/test_quick_read_page.py` (T03): `test_a_full_read_sends_known_and_compare_at`; `test_a_quick_read_leaves_the_quick_check_alone`.

## 7. Do-not list
- No model field and no migration (that is the owner decision above). Do not touch `inbox/migrations/`.
- No automatic fallback, no change to `wantsQuick()` or the stop rule based on the count.
- Do not copy the stop rule into `inbox/`; the server only counts from the index it is given.
- No new helper endpoint. No new dependency, no CI change, no unrelated refactor.

## 8. Acceptance criteria
- `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`: clean.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run`: "No changes detected".
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all pass, real output pasted (Chromium skips reported).
- `grep -n "HELPER_VERSION =" laptop/helper.py` is main's value + 1.

## 9. Docs in the same PR
- ADR (next free number): "Compare check for the quick read" (the split, the definition of missed, `compare_at` / `quick_miss`, browser storage and the declined schema option).
- Change note `docs/changes/2026/<PR date>-quick-read-compare-check.md`; `docs/INDEX.md`; `docs/architecture/components/laptop-bot.md`; `docs/architecture/components/inbox.md` (the import's `compare_at`); `docs/testing/strategy.md`. "Unverified against the real site."
