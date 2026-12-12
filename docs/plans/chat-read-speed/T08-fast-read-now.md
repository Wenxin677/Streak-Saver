# T08: Fast Read now in the warm window

- Status: planned, not started
- Depends on: T07 merged; uses T02 (`partial` import flag) and T03 (`known`/`quick` on `POST /scan`, `scan.quick_verdict`, `stats.partial`, the schedule in `autoread.js`) as their task files define them; idea 9, decision 6
- Branch: `feat/fast-read-now`; one PR
- Unverified against the real site: whether TikTok updates its top rows in place when a message arrives (the top refresh depends on it), and how a `MutationObserver` behaves in an off-screen window. Code defensively: a missed change only means the owner presses Read now.

## 1. Goal and out of scope
When a warm window opens it reads the whole list once and keeps the result in the helper's memory. Read now, when the account's warm window is ready, becomes T03's quick read run in that open window (only the newest rows) and is imported with T02's `partial` flag. While the owner is on the site and plugged in, list changes in the active account's window make the site start that quick read by itself.
Out of scope: changing T03's stop rule, oddities or schedule; changing the import (T02); constant scrolling; anything that lets a quick read hide or remove chats.

## 2. Decisions made
- **Reuse T03 unchanged.** The quick read is `scan.read_chats(..., known=..., quick=True)` (via `scan.read_page`, T05) with the site's read plan as `known`, exactly as T03 sends it. Nothing in T08 compares rows itself. `stats.partial` stays the helper's honest answer: true only when T03's stop rule ended the read; a quick read that fell back is a full read and is posted as one.
- **The kept list** (`WarmWindow.kept`) is the result of the last full read in that window: the opening read, or a later full request. It is never merged with quick-read rows, so it is always a real full read. Its one use: a full request (for example the site-open read after a new day, or Read chats) is answered from `kept` without scrolling when it is fresh: taken at most `KEPT_FULL_S = 120` s ago, no job ran in the window since, and the change counter (below) has not moved. Otherwise the window reads in full and replaces `kept`. The answer carries the stats of the read that made it.
- **The opening read** is the window's first job (state `busy`, so never closed during it). It is not posted to the site (only the page can post, with CSRF).
- **Read now becomes quick only in a ready warm window.** T03 makes Read now always full. Here `nyroReadNow` uses the quick path when all hold: T03's `wantsQuick()` is true for this account, the helper's `/status` lists this account's window with `state: "ready"`, and `version >= QUICK_WARM` (this task's `HELPER_VERSION`). Otherwise it stays full as T03 says. Reason: a quick read is only worth it when no launch is needed.
- **The top refresh is a signal, not a read.** A page script (`MutationObserver` on the chat list) counts changes. The owner thread checks the count each `TICK_S` (T05); a change raises the window's `seq`. The site sees it in the next `/warm` answer and starts the same quick Read now. No scrolling, no second read path.
- **When the top refresh runs:** only for the active account's window (last beat's `profile`), only while a beat arrived in the last `ON_SITE_S` (T05), only when `policy.top_refresh` (T06), only when not busy, at most one `seq` rise per `TOP_SIGNAL_MIN_S = 30` s.
- **A full read repeats on T03's schedule** (site-driven); in the warm window a full request is a full `read_page` in the open page (or the fresh `kept`).
- **Kept list invalidation** (helper only): window closed for any reason (idle, policy, problem, quit, update): gone with it. Any `goto` (stale reload, T05): dropped. Sign-out: the health check closes the window: gone. A failed read: dropped. Any job (send, quick read): `kept` stays but is no longer fresh, so it is never reused as a full answer. A rename or new chat shows as a list change (counter moves): no longer fresh. Account switch: lists are per profile, nothing to drop; T03 reads in full after a switch anyway.
- `HELPER_VERSION` = main's value + 1. Skew: with an older helper `QUICK_WARM` is not met, Read now stays full, and `/warm` entries have no `seq`, so no top refresh.

## 3. Steps in order
1. `laptop/warm.py`: `kept`, `kept_at`, `kept_stats`, `seq`, `top_base`, `jobs_since_kept`; the opening read; `TOP_WATCH` and `TOP_COUNT`; the change check in the owner thread's idle loop; `seq` in each entry.
2. `laptop/warm.py`: `read_job(...)` (section 4). `laptop/helper.py` `_scan_work`: build the warm job with the request's `known`/`quick` and copy `LAST_STATS` or `kept_stats` into the answer as T01/T03 do today.
3. `assets/js/autoread.js`: `QUICK_WARM` constant; `nyroReadNow(opts)` takes optional `{quiet: true}` and picks the quick path as in Decisions (reuse T03's `begin(s, onOpen)` with `onOpen` true; do not copy it); `quiet` shows a toast only when the import reports new chats, renames or changes.
4. `assets/js/warm.js`: per profile `lastSeq`; on a rise for the active profile, `window.nyroReadNow({quiet: true})`.
5. Tests, then docs: amend the T05 ADR with "Kept list and top refresh"; change note `docs/changes/2026/<date>-fast-read-now-warm.md`; `docs/INDEX.md`; `laptop-bot.md`; `docs/architecture/components/inbox.md` (Read now may be partial in the warm window; only full reads hide); `docs/testing/strategy.md`; `threat-model.md` T16 note: the helper holds the last full read's chat names in memory per window (never on disk or in the log).

## 4. Interfaces
`laptop/warm.py`:
- `KEPT_FULL_S = 120`, `TOP_SIGNAL_MIN_S = 30`, `TOP_ROWS = 5`.
- `TOP_WATCH` (JS string; `page.evaluate(TOP_WATCH, [sel.CHAT_LIST, sel.CHAT_ROW, TOP_ROWS])` after every page load in the window): sets `window.__nyroTop = 0` and one `MutationObserver` on the first `sel.CHAT_LIST` element (`childList`, `subtree`, `characterData`) counting mutations inside the first `TOP_ROWS` rows or that add or remove a row. Returns `false` and does nothing without a list. A second install keeps one observer (`window.__nyroTopObserver` guard).
- `TOP_COUNT = "() => window.__nyroTop || 0"`.
- `WarmWindow` adds `kept: list[dict] | None`, `kept_at`, `kept_stats: dict | None` (a copy of `scan.LAST_STATS` after that read), `seq: int` (only goes up), `top_base: int`, `jobs_since_kept: int`.
- `read_job(*, known=None, quick=False, found=None, say=None)` returns a job `(page, context, sel, should_stop, ids, window) -> list[dict]`. Full (`not quick`) and fresh `kept`: return a copy of `kept`, restore `kept_stats` into `scan.LAST_STATS`. Full otherwise: `goto` if stale else `sender.scroll_to_top`, `scan.read_page(...)`, then `kept`, `kept_at`, `kept_stats` set (only when `LAST_STATS` says the read was not partial). Quick: `scroll_to_top`, `scan.read_page(..., known=known, quick=True)`; a T03 fallback that read to the end also refreshes `kept`. Every job ends with `scroll_to_top`, resets `top_base` to `TOP_COUNT`, and adds 1 to `jobs_since_kept` unless it set `kept`.
- Entry adds `"seq": int`.
- Errors: a `PlaywrightError` or `ScanError` in a job drops `kept`, is raised as today, and the window closes after the job.
`laptop/helper.py`: no new route; `_scan_work`'s warm path passes `known` and `quick` to `read_job`. The `/scan` answer shape is T03's.
`assets/js/autoread.js`: `QUICK_WARM` (equals this task's `HELPER_VERSION`). The quick path needs the `/status` answer `nyroReadNow` already fetches: `s.warm` holds an entry with `profile` equal to this page's profile and `state === "ready"`.
`assets/js/warm.js`: `lastSeq` per profile, set by the first answer without action; a rise for the active profile calls `nyroReadNow({quiet: true})`; a refusal or failure is silent.
Logged: `"Nyro read in the warm window: quick|full|kept in N s"` and `"Nyro top of the list changed"`; no names, keys or chat counts.

## 5. Invariants and edge cases
- A quick read or a top-refresh signal never hides, removes or counts a miss: the import's `partial` comes from the helper's `stats.partial` (T03), and `kept` is never posted as anything but the full read it was.
- `kept` is reused only as a whole, recent, untouched full read; never stitched with quick rows.
- No scroll for the top refresh; the window scrolls only inside a job.
- The top refresh never runs on battery rules, below 20%, off the site, or for another account's window.
- At most `scan.MAX_CHATS` chats in `kept`, one list per window, at most `MAX_WARM_WINDOWS` lists.
- Read now during the opening read waits behind it in the window's queue.
- Observer missing: `TOP_COUNT` stays 0; then `kept` is fresh only by time and "no job since", still within 120 s.
- A `seq` rise while something runs: the read gets 409 and stays quiet; the next rise tries again. Two tabs: the second gets 409.

## 6. Tests (by behaviour name)
`laptop/test_warm.py` (fake page and clock): `test_a_new_window_reads_the_whole_list_once_and_keeps_it`, `test_the_opening_read_is_not_closed_by_the_idle_clock`, `test_a_quick_request_runs_t03_quick_read_in_the_open_page`, `test_a_full_request_within_two_minutes_and_no_change_uses_the_kept_list`, `test_a_full_request_after_a_list_change_reads_again`, `test_a_full_request_after_a_send_reads_again`, `test_a_quick_read_never_replaces_the_kept_list`, `test_a_reload_drops_the_kept_list`, `test_a_failed_read_drops_the_kept_list`, `test_a_list_change_raises_seq_on_plugged_in_power`, `test_no_seq_rise_on_battery_rules`, `test_no_seq_rise_when_the_owner_left_the_site`, `test_no_seq_rise_for_another_accounts_window`, `test_our_own_scrolling_never_raises_seq`, `test_seq_rises_at_most_once_per_30_seconds`.
`inbox/tests/test_browser_page.py`: `test_top_watch_counts_changes_in_the_top_rows_only`, `test_top_watch_installed_twice_keeps_one_observer`, `test_top_watch_without_a_list_does_nothing`.
`laptop/test_helper_scan.py`: `test_a_warm_quick_read_answers_with_t03_stats`, `test_a_kept_answer_carries_the_kept_stats`, `test_warm_entries_carry_seq`.
`inbox/tests/test_quick_read_page.py` (T03's file): `test_read_now_is_quick_when_the_warm_window_is_ready`, `test_read_now_stays_full_without_a_ready_window`, `test_read_now_stays_full_on_an_older_helper`.
`inbox/tests/test_warm_beat.py`: `test_a_seq_rise_starts_a_quiet_read_now`, `test_the_first_seq_only_sets_the_baseline`, `test_a_quiet_read_with_nothing_new_shows_no_toast`.

## 7. Do-not list
No change to `quick_verdict`, the oddities or the schedule; no second quick-read implementation; no merging of quick rows into `kept`; no timed or constant scrolling; no posting from the helper; no kept list on disk; no new endpoint; no dependency, schema or CI change.

## 8. Acceptance criteria
`uv sync --frozen`; `uv run ruff check .`; `uv run ruff format --check .`; `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run` (no changes); `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test` all green with the tests above. `HELPER_VERSION` is main's value + 1 and `QUICK_WARM` equals it. ADR section, change note, INDEX, laptop-bot.md and inbox.md updated, each saying "Unverified against the real site". Diff scanned for attribution.
