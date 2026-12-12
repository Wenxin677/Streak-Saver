# T05: Warm window for one account

- Status: built (PR pending); [ADR-0017](../../decisions/ADR-0017-warm-window-owner-thread.md)
- Depends on: T04 merged (T01 to T04 in [README.md](README.md)); idea 6, decision 3
- Branch: `feat/warm-window`; one PR
- Unverified against the real site and real laptops: window flags, Page Visibility and focus behaviour, TikTok keeping a long-open Messages page live. Code defensively; every warm failure falls back to today's cold launch.

## 1. Goal and out of scope
Keep one hidden TikTok window open for the active account while the owner is on the site, so Read now and Send now skip the browser launch. The helper keeps the idle clock and closes the window about 10 minutes after the last heartbeat.
Out of scope: battery rules (T06), more than one window (T07), quick reads in the window and the top refresh (T08), any change to what a read or send does once the page is open.

## 2. Decisions made
- **One owner thread per window.** Playwright's sync API must be used from the thread that started it, so a new `laptop/warm.py` runs each window in its own daemon thread that owns `sync_playwright()`, the context and the page, and runs jobs handed to it through a `queue.Queue`. This changes the helper's concurrency model: ADR required.
- **The helper decides, the site reports.** The site only sends heartbeats; the helper owns the idle clock, staleness and closing.
- **Heartbeat** every 30 s, only while `document.visibilityState === "visible"` and `document.hasFocus()`; one at once on `visibilitychange` to visible and on window `focus` (at most one per 10 s). That is how Nyro starts waking the window when the owner returns.
- **Idle close** after `IDLE_PLUGGED_S = 600` s without a heartbeat, plain `context.close()`, never while a job runs (it closes when the job ends).
- **Stale reload** when the page was loaded over `STALE_S = 900` s ago: `page.goto(sel.MESSAGES_URL)` between jobs, or before a job that finds it stale. 15 minutes because a long-open single-page app may stop updating (unverified); cheap compared with a relaunch.
- **No new 409 for heartbeats.** A heartbeat never starts a window while a read, send or update is going; it only refreshes the clock and answers. The next heartbeat (30 s later) opens it.
- **The pool never opens a window while any run is going** (`HelperCore` passes `is_busy`). With one read or send at a time overall, the cold path and the warm window can never share a profile folder.
- **Any warm failure before a job's real work starts** (window not ready in time, closed page, signed out, no chat rows) closes the window and raises `warm.WarmUnavailable`; the caller then runs today's cold path. So sign-out messages and the `login` phase stay exactly as today.
- **Connect (visible window) never uses the warm window**: it closes that profile's window first, waits for the close, then launches as today.
- **Settings switch "Keep TikTok ready"**, default on (owner's preference), stored in `localStorage` key `nyroWarm` ("off" disables), like `autoReadChats`.
- **Skew:** the site uses the warm window only when `/status` has `can_warm: true`. `POST /warm` ignores unknown body keys (so T06 to T08 sites work with this helper). An older helper answers 404: the page stops its heartbeats quietly.
- `HELPER_VERSION` = main's value + 1 (read it on the branch; do not assume).

## 3. Steps in order
1. `laptop/scan.py`: extract the body of `_scan_once` between page open and `finally` (from `wait_for_chats` through `read_me` and its `except` clauses) into `read_page`; `_scan_once` keeps `launcher`, `goto`, calls it, keeps the `finally: context.close()`. Keep T01's timing as merged: `launch_ms` and `total_ms` stay in `_scan_once`; the `load_ms` and text-wait timing move with their code (in the warm window `launch_ms` is 0). Keep T03's `known`/`quick` pass-through to `read_chats`. No behaviour change; existing tests must pass unchanged.
2. `laptop/sender.py`: likewise extract the `try` body and its `except` clauses of `send_chats` into `send_on_page`; `send_chats` keeps launch and the `finally` close.
3. New `laptop/warm.py` (section 4). Add it to `inbox/laptop_install.py` `BUNDLE_FILES` and to the helper's import block (both import forms, as `scan`/`sender` are).
4. `laptop/helper.py`: `warm_pool=None` kwarg on `HelperCore.__init__`; routes `POST /warm`, `POST /warm/close` (add both paths to the `known` tuple); `/status` fields; warm routing in `_scan_work` and `_work_handles`; `_quit` and `_update` close windows first; `main()` builds `warm.WarmPool(profile_dir=profile_dir, is_busy=...)` and calls `pool.start()`.
5. New `assets/js/warm.js`; `<script>` in `templates/base.html` right after `autoread.js` (same `defer`).
6. Settings switch in `templates/inbox/connection.html` (the Advanced card that holds `autoread-toggle`) and its handler in `assets/js/settings.js`.
7. Tests (section 6), then docs: ADR (next free number) "Warm TikTok window and its owner thread"; change note `docs/changes/2026/<date>-warm-window.md`; `docs/INDEX.md`; `laptop-bot.md` new section "Warm window (helper version N)"; `threat-model.md` T16 row (new endpoints, 1 KB cap, accepted risk); `docs/testing/strategy.md`.

## 4. Interfaces
`laptop/scan.py` (new): `read_page(page, context, sel, should_stop, say, *, ids=None, found=None, known=None, quick=False) -> list[dict]` (`known`/`quick` as T03 defines them). Raises `ScanError`/`SignInNeeded` exactly as `_scan_once` does today.
`laptop/sender.py` (new): `send_on_page(page, context, sel, handles, dry_run, should_stop, *, emoji_only=False, background=False, out, navigate=True) -> dict`. With `navigate=False` it skips the first `goto` and calls the existing `scroll_to_top(page, sel)` instead; the `reload` closure is unchanged.
`laptop/warm.py` (new):
- Constants: `IDLE_PLUGGED_S = 600`, `STALE_S = 900`, `OPEN_WAIT_S = 60` (chat rows must show within this), `TICK_S = 5`, `CLOSE_WAIT_S = 20`, `ON_SITE_S = 75` (a heartbeat this recent means the owner is on the site; used from T08).
- `class WarmUnavailable(Exception)`: no healthy window; the caller uses the cold path.
- `class WarmWindow(key, path, *, launcher=scan.launch, selectors=None)`: `start()` starts the owner thread, which launches with `background=True`, attaches an `scan.IdCollector` (`page.on("response", ...)`), goes to `MESSAGES_URL` and waits for rows (`scan.wait_for_chats(..., wait=OPEN_WAIT_S)` with a `say` that raises `SignInNeeded` on `login` when `scan._signed_in` is false). `run(job, should_stop, timeout)` blocks the calling thread until the owner thread ran `job(page, context, sel, should_stop, ids, window)` (`ids` is the window's `IdCollector.ids`; `window` is the `WarmWindow`, used from T08); returns its result or re-raises its exception. `close(reason)` asks for a plain close (deferred while a job runs). `join(timeout)`. Read-only: `state` in `"opening" | "ready" | "busy" | "closing" | "off"`, `problem` in `"" | "signin" | "check"`, `loaded_at`, `beat_at`.
- `class WarmPool(*, profile_dir, is_busy, make_window=WarmWindow, clock=time.monotonic)`: `beat(profile) -> list[dict]`; `run_in(profile, job, should_stop) -> result` (waits up to `OPEN_WAIT_S` for an opening window; raises `WarmUnavailable` when none is healthy, after any closing window for that profile has finished, up to `CLOSE_WAIT_S`); `close(profile=None) -> int`; `close_all(wait_s)`; `state() -> list[dict]`; `tick()` (idle close, stale reload request, open the wanted window); `start()` runs `tick()` every `TICK_S` in a daemon thread. T05 wants at most one window: the last beat's profile; a beat for another profile closes the old window first and opens the new one only after the close finished.
- Health check before each job (owner thread): page not closed, URL starts with `MESSAGES_URL`, `scan._signed_in`, at least one `sel.CHAT_ROW`. Fails: close, then `WarmUnavailable`.
`laptop/helper.py`:
- `POST /warm` body (JSON object, `Content-Length` 0 means `{}`): `profile` (optional, `clean_profile` rules). Cap `WARM_MAX_BODY = 1024`: over it 413 unread; bad length or not an object 400; bad profile 400; unknown keys ignored; `self._updating` 409; no pool or no Playwright 404 `{"error": "Not available."}`. Otherwise 200 `{"warm": [entry...]}`.
- `POST /warm/close` body optional `{"profile": key}`; none closes all. 202 `{"closing": n}`. Same cap and checks.
- Entry: `{"profile": str, "state": str, "problem": str}`. A window with a problem stays listed as `"off"` until a cold read or send of that profile succeeds (`pool.clear_problem(profile)`), so a signed-out profile is not relaunched every 30 s.
- `/status` adds `can_warm` (pool present and `scan_installed()`) and `warm` (the entry list, `[]` without a pool).
- `_scan_work`: when `background` is true (T03's `known`/`quick` passed through unchanged), try `pool.run_in(profile, job, stop)` with a job that calls `read_page` (fresh page: `scroll_to_top` first; stale: `goto` first); on `WarmUnavailable` run `self.scan_chats(...)` as today. When `background` is false: `pool.close(profile)`, wait, then today's path. `_work_handles`: same with `send_on_page(navigate=False)`.
- `_quit` and `_update`: `pool.close_all(CLOSE_WAIT_S)` first; `/warm` answers 409 while `_updating`.
- Log (stdout, `helper.log`): only `"Nyro warm window opened in N s"`, `"... closed (idle|stale|signin|check|asked|quit) after N s"`. Never a profile key, name, URL, cookie or token.
`assets/js/warm.js` (new): reads `#autoread` `data-url`, `data-profile`, `data-linked` at each beat; token from `localStorage` `laptopHelperToken`. Runs only when linked, token present, `nyroWarm` not "off", and the first `GET /status` said `can_warm: true`. 404 or 403 on `/warm` stops the loop for this page; network errors are silent. Listens for `nyro:warm` (from settings.js, `detail.on`): off sends `POST /warm/close`.
Settings markup: `<input type="checkbox" class="set-check-box" id="warm-toggle" checked>` with label "Keep TikTok ready while this site is open" and meta "A hidden TikTok window stays open so Read now and Send now start faster. It closes about 10 minutes after you leave. Saved in this browser."

## 5. Invariants and edge cases
- Never close, reload or touch a window during a job; `close` while busy closes right after the job.
- Never two things on one profile folder: no open while `is_busy()`, cold path only after `WarmUnavailable` (which guarantees no window for that profile is open, opening or closing).
- Heartbeat during closing: answered, nothing started; the next beat after the close opens a new window.
- A read starting while its window is closing: `run_in` waits for the close (up to `CLOSE_WAIT_S`), then `WarmUnavailable`; if the close does not finish in time the run fails with `ScanError("Nyro is closing the TikTok window. Try again in a minute.")`.
- A job that crashes the page mid-way keeps today's partial-send rules (`send_on_page`'s `except` clauses); the window is closed after the job.
- `/stop` stops the job, not the window. Window crashed by the owner closing it: next health check fails, cold path.
- Several site tabs: beats are idempotent. Tab hidden, minimised or unfocused: no beats; the helper closes after 10 minutes.
- Owner switches account (full reload today): the new page's beats name the new profile; old window closes, new one opens after.

## 6. Tests (by behaviour name)
`laptop/test_warm.py` (new, fake window and fake clock; no browser): `test_a_beat_opens_one_window_when_nothing_runs`, `test_a_beat_while_a_run_is_going_opens_nothing`, `test_the_window_closes_after_ten_idle_minutes`, `test_an_idle_window_is_not_closed_during_a_job`, `test_a_close_asked_during_a_job_happens_after_it`, `test_a_stale_window_reloads_between_jobs`, `test_run_in_falls_back_when_the_window_is_signed_out`, `test_run_in_waits_for_a_closing_window_before_falling_back`, `test_a_beat_for_another_profile_closes_the_old_window_first`, `test_a_signed_out_profile_is_not_reopened_until_cleared`.
`laptop/test_helper_scan.py`: `test_warm_needs_token_origin_and_host`, `test_warm_body_over_the_cap_is_413_and_not_read`, `test_warm_bad_profile_is_400`, `test_warm_unknown_keys_are_ignored`, `test_warm_during_update_is_409`, `test_status_reports_can_warm_and_windows`, `test_background_read_uses_the_warm_window`, `test_read_falls_back_to_a_cold_launch_when_warm_is_unavailable`, `test_connect_closes_the_warm_window_before_launching`, `test_send_uses_the_warm_window`, `test_quit_closes_warm_windows`, `test_nothing_secret_is_logged_by_the_warm_window`.
`laptop/test_scan.py`, `laptop/test_sender.py`: existing tests unchanged and green after the extraction; add `test_send_on_page_without_navigate_scrolls_to_top`.
`inbox/tests/test_warm_beat.py` (new, Chromium, fake fetch, fake clock, like `test_autoread_progress.py`): `test_beats_every_30_seconds_while_visible_and_focused`, `test_no_beat_while_hidden`, `test_a_beat_goes_at_once_on_return_to_the_tab`, `test_no_beat_when_can_warm_is_missing`, `test_a_404_stops_the_beats`, `test_switch_off_stops_beats_and_closes`.
`inbox/tests/test_laptop_install.py`: `test_bundle_carries_warm_py`.

## 7. Do-not list
No new dependency, no CI change, no schema change, no `Origin`/`Host`/token change, no visible window from the warm path, no freeze or minimise step, no idle setting, no change to `read_chats` or `send_loop` logic, no refactor beyond the two extractions. Do not keep the idle clock in the page.

## 8. Acceptance criteria
`uv sync --frozen`; `uv run ruff check .`; `uv run ruff format --check .`; `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run` (no changes); `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test` all green, including the new tests above. `HELPER_VERSION` is main's value + 1. `grep -rn "warm" docs/INDEX.md` finds the ADR and the change note. Diff scanned for attribution.
