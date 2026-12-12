# T01: Timing log for the chat read

- Status: planned, not started
- Depends on: nothing (first task of [README.md](README.md))
- Branch: `feat/read-timing-log`

## 1. Goal and out of scope
Record how long each phase of a chat read takes, return it from the helper's `GET /scan`, and show it on the Settings page, so later tasks can be measured. No change to what is read, how it is read, or any wait.

Out of scope: any speed change, the quick read (T03), the compare check (T04), storing times on the server, showing times anywhere but Settings.

## 2. Decisions made (do not reopen)
- Times live in `scan.LAST_STATS["times"]` and reach the page through the existing `stats` object of `GET /scan`. Reason: `stats` already carries read diagnostics (`HelperCore._scan_work`); no new endpoint.
- Phases (whole milliseconds): `launch_ms` (browser launch), `load_ms` (page load until the first chat row: `page.goto` plus `wait_for_chats`, so a sign-in wait counts here), `names_ms` (the wait for a row with text in `_scan_once` plus time in `_read_settled` before the last new chat), `scroll_ms` (time in `_end_state` and `_scroll_once` before the last new chat), `end_ms` (from the last new chat to the stop: the end-of-list wait), `total_ms` (all of `_scan_once`, window close included). Reason: the phases do not overlap, so they add up to about `total_ms`.
- The save is timed by the page that posts `POST /inbox/import/`, not the helper (the helper never sees the import). It is kept in this browser's `localStorage` key `nyroReadSave` as JSON `{"ms": int, "at": epoch ms}`. Reason: no schema change.
- The Settings page shows the helper's last read, whichever account it was for (the helper keeps one `_scan` state). Said plainly on the page.
- `HELPER_VERSION` goes up by one from main's value. The site needs no version check: an older helper has no `times` and the line stays hidden.

## 3. Steps in order
1. `laptop/scan.py`, `read_chats`: add the four running totals described in Decisions; at each new chat (where `last_new` is set) copy the current names and scroll totals; at the end set `LAST_STATS["times"] = {"names_ms", "scroll_ms", "end_ms"}` from the copies and `time.monotonic() - last_new`. Put it in the existing `LAST_STATS.update(...)` call.
2. `laptop/scan.py`, `_scan_once`: time `launcher(...)`, `page.goto(...)` plus `wait_for_chats(...)`, and the `filter(has_text=...).first.wait_for(...)` block. After `read_chats` (next to `LAST_STATS["me"] = ...`) merge them in with `LAST_STATS.setdefault("times", {})` (the `read_chats` stand-in in `ReopenToSignInTests` sets no `times`): `launch_ms`, `load_ms`, and add the text wait to `names_ms` (`.get("names_ms", 0)`). After the `with sync_playwright()` block, before `if not chats`, set `total_ms`.
3. `laptop/helper.py`: `HELPER_VERSION` = main's value + 1. In `_scan_work`, add `"times"` to the copied stats keys, passed through new `clean_times(value)`.
4. `templates/inbox/connection.html`: under the `set-facts` div add `<p class="set-meta" id="read-times" hidden></p>`.
5. `assets/js/laptop.js`: new `showReadTimes()`; call it at the end of the up-to-date branch of `checkHelper` (after the "Running, up to date" line). In `sendChats`, time the import `fetch` and on success write `nyroReadSave`.
6. `assets/js/autoread.js`, `save(chats, me)`: time the import `fetch`; on `r.ok` write `nyroReadSave` with the same `put` helper.
7. Tests (section 6), then docs (section 9).

## 4. Interfaces
- `scan.LAST_STATS["times"]`: dict of the keys above, each a non-negative `int`. `read_chats` called alone (tests) sets only `names_ms`, `scroll_ms`, `end_ms`.
- New `helper.clean_times(value) -> dict`: keeps only the six known keys whose value is an `int` (not `bool`) from 0 to 3_600_000; anything else is dropped; a non-dict gives `{}`. `_scan_work` puts `stats["times"]` only when the result is not empty.
- `GET /scan` (helper): when a read worked, `stats` may hold `times`. All other keys unchanged.
- `showReadTimes()` in `laptop.js`: `call("GET", "/scan")`; when status is 200 and `data.stats.times` is an object, writes one line with `textContent` only: `Last read: launch 1.2 s, page 3.4 s, names 2.0 s, scroll 8.1 s, end of list 4.0 s, save 0.6 s, total 19.3 s.` Each part only when its number is finite and from 0 to 3_600_000; `save` comes from `nyroReadSave` (`JSON.parse` in try/catch). Then `hidden = false`. Any failure, 403, a running read or no `times`: the line stays hidden, no message.
- Seconds: `(ms / 1000).toFixed(1) + " s"`.

## 5. Invariants and edge cases
- No wait, poll interval, stop rule or `found` call changes. `rows`, `chats`, `stop`, `fast_end` etc. stay exactly as today.
- A read that raises sets no stats on the page (unchanged: `_scan_work` copies stats only `if chats and stats`).
- `scan()` with `reopen_to_sign_in`: two `_scan_once` runs; the times are those of the second. Accepted.
- `LAST_STATS` is cleared inside `read_chats`; the `_scan_once` additions must come after it, as `me` does today.
- `localStorage` may throw (private mode): every read and write in try/catch; the page works without it.
- No chat name, handle or token in `times` or in any log line.

## 6. Tests to write (by behavior)
`laptop/test_scan.py`:
- `test_a_read_records_names_scroll_and_end_times` (use `_page_run` with `LAZY_PAGE`, as `FastEndTests` does): the three keys exist, are ints, are >= 0.
- `test_end_time_covers_the_quiet_rounds_before_the_stop` (`CLOCK_PAGE`, `SCROLL_WAIT_MS` patched to 300, as `StallTimeTests`): `end_ms >= STALL_ROUNDS * 300`.
- `test_scan_once_adds_launch_load_and_total_times`: a fake launcher and fake page in the style of `ReopenToSignInTests` with `read_chats` and `wait_for_chats` patched; `launch_ms`, `load_ms`, `total_ms` present, `total_ms` >= `launch_ms`.

`laptop/test_helper_scan.py`:
- `test_scan_state_has_the_read_times`: `LAST_STATS` patched with `times`; `GET /scan` `stats.times` equal.
- `test_bad_read_times_are_dropped`: strings, negatives, `True`, over the cap, unknown keys, a list: dropped; nothing left means no `times` key.
- Rename `test_status_version_is_<main>` to the new value and assert it.

New `inbox/tests/test_read_times.py` (laptop.js in Chromium with a fake `fetch`, modelled on `inbox/tests/test_autoread_progress.py`; the fixture needs the ids `laptop.js` reads: `helper` with its `data-*`, `helper-token`, `helper-state`, `helper-check`, `helper-run`, `helper-test`, `helper-stop`, `helper-quit`, `helper-forget`, `helper-connect`, a `[data-helper-status]` element, and `read-times`):
- `test_settings_shows_the_last_read_times`; `test_the_save_time_comes_from_this_browser`; `test_an_old_helper_without_times_shows_nothing`; `test_read_times_are_never_html` (a `<b>` in a value is not rendered).

`inbox/tests/test_autoread_progress.py`:
- `test_a_saved_read_records_its_save_time`: after the import, `localStorage.nyroReadSave` has `ms` >= 0.

## 7. Do-not list
- Do not change any wait constant, the stop rule or the order of steps in `read_chats`.
- Do not add a site endpoint, a model field or a migration. Do not log times with names.
- Do not reuse `scanQuery` or `_scan_details` (the picker's numbers) for times.
- No new dependency, no CI change, no unrelated refactor.

## 8. Acceptance criteria
Run what CI runs (README "How one task runs" step 3) and paste the real output:
- `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`: clean.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run`: "No changes detected".
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all pass, new tests included (a Chromium skip must be reported, not hidden).
- `grep -n "HELPER_VERSION =" laptop/helper.py` shows main's value + 1.

## 9. Docs in the same PR
- ADR (next free number, ADR-0013 if none was added since): "Read timing in the scan stats" (`GET /scan` `stats.times`, save time in the browser).
- Change note `docs/changes/2026/<PR date>-read-timing-log.md` (template in `docs/rules/doc-templates.md`).
- `docs/INDEX.md`: the ADR and the change note.
- `docs/architecture/components/laptop-bot.md`: a "Read timing (helper version N)" paragraph; "Unverified against the real site".
- `docs/testing/strategy.md`: the new tests.
