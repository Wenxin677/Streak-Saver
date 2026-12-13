# T09: Send or read all accounts, one after the other

- Status: built, PR pending (built: the helper is version 36; the list is `GET /streaks/send-list/<pk>/`; see [ADR-0018](../../decisions/ADR-0018-send-and-read-all-accounts-from-the-page.md) and the [change note](../../changes/2026/2026-12-13-all-accounts-send-read.md) for what the code really does)
- Depends on: T08 merged; idea 8, decision 7
- Branch: `feat/all-accounts-send-read`; one PR
- Unverified against the real site and real laptops: several accounts sent from one laptop in a row; TikTok's reaction is unknown. Runs are strictly one after the other with a gap; the "run together" switch is out of scope. An earlier visual mock-up of this design is not part of the repository; the layout is described below in words and is the reference.

## 1. Goal and out of scope
From the dashboard the owner can send to, or read, several linked accounts one after the other, switch accounts with no page reload, and see each account's live state. The Streaks page shows one account at a time as tabs.
Out of scope: running accounts at the same time, any helper-side queue of accounts, changing what one send or read does, the profile card's own switch (it keeps its reload; follow-up in `docs/backlog.md`), schema changes.

## 2. Decisions made
- **The site drives the list, one helper call at a time** (existing `POST /run` and `POST /scan` with `profile`). Why simpler and safer: the helper keeps "one run, one account" with its tested 409 rule; no list state in the helper to lose on restart or update; only the page can post the send log and the import (CSRF), so a page must be there between accounts anyway; a pause needs the owner. Cost: closing the tab stops the list after the current account. The list is saved in `localStorage` and the dashboard offers Resume; it never resumes by itself (no surprise sends).
- **Order:** the ticked accounts in the order shown (by `pk`; built that way after review, not "active first"), `ACCOUNT_GAP_MS = 5000` between accounts. Read all: every linked account, same order and gap.
- **Pause all on sign-in or check problems:** a run ending with `problem_kind` `"signin"` or `"check"`, or a read reaching phase `login` (the page calls `POST /stop` as autoread does today), pauses the list: nothing more starts; the row says why; Resume restarts from that account.
- **Helper additions** (small, additive): `/status` `busy` says which account is running; `/result` and `GET /scan` carry `problem_kind`. Sign-out in a background send raises `scan.SignInNeeded` (a `ScanError` subclass, same text `sender.SIGN_IN_AGAIN`), and `scan.wait_for_chats` raises new `scan.ChatsNotShown` (subclass, same text) on its time-out, so existing catches are unchanged.
- **Switch with no reload:** a new inline mode of `inbox:account_switch` answers with an `HX-Trigger` event instead of `HX-Refresh`; a small script updates `#autoread` and re-fetches `#main` with `window.streakNav.fetchPage`. On any failure it falls back to `location.reload()` (today's behaviour). Scripts must read the account and profile from `#autoread` when they act, not once at load.
- **Send list per account at run time:** new `streaks:send_list` JSON view, so each account's chats are fresh when its turn comes.
- **Accessibility:** real `<button>`s and `<input type="checkbox">` with `<label>`; at least 44 by 44 px targets; one polite `aria-live` region per box for progress (announced at account boundaries and every 25%, not every poll); rings are `aria-hidden` with the same state in text; state is never shown by colour alone; ring motion off under `prefers-reduced-motion`.
- `HELPER_VERSION` = main's value + 1. Skew: with an older helper `busy` and `problem_kind` are missing; rows then show only "Nyro is busy" and a failed run with a problem text pauses the list too (safe side).

## 3. Steps in order
1. Helper: `scan.ChatsNotShown`; `sender.send_chats` raises `scan.SignInNeeded(SIGN_IN_AGAIN)`; `HelperCore` keeps `self._busy` and sets `problem_kind`.
2. Server: `streaks.views.send_list` and its URL; inline switch in `inbox.views.account_switch`; `streaks.views.home` adds `accounts` (from `inbox.services.owner_accounts`) and `max_accounts` (`inbox.services.MAX_ACCOUNTS`).
3. Templates: new `templates/streaks/_accounts.html` (right column), dashboard card controls in `templates/streaks/dashboard.html`, account tabs in `templates/inbox/inbox.html`.
4. Scripts: new `assets/js/account-switch.js`; `autoread.js` and `send-all.js` read `#autoread` at call time and expose per-account functions; new `assets/js/run-all.js`; both new scripts added to `templates/base.html` after `send-all.js`. Styles in `assets/css/app.css`.
5. Tests, then docs: ADR (next free number) "Send and read all accounts from the page, one at a time"; change note `docs/changes/2026/<date>-all-accounts-send-read.md`; `docs/INDEX.md`; `laptop-bot.md` (`busy`, `problem_kind`); `docs/architecture/components/streaks.md` and `inbox.md` (inline switch, send list, tabs); `threat-model.md` (T20 row: `send_list` is login-only, own accounts only, read-only); `docs/testing/strategy.md`; a `docs/backlog.md` item for the profile card's inline switch.

## 4. Interfaces
Helper (`laptop/helper.py`, `laptop/scan.py`, `laptop/sender.py`):
- `/status` adds `"busy": {"kind": "send" | "read", "profile": str} | null` (set under `self._lock` where `_running` or `_scan["running"]` is set; cleared with them).
- `/result` and `GET /scan` add `"problem_kind": "" | "signin" | "check"`: `"signin"` for `scan.SignInNeeded`, `"check"` for `scan.ChatsNotShown`, else `""`. A scan still in phase `login` keeps today's shape.
Server:
- `GET /streaks/send-list/<pk>/` (`streaks:send_list`, `@login_required`, `@require_GET`): 404 unless `pk` is one of `request.user`'s accounts; else `{"account": pk, "profile": key, "label": label, "linked": bool, "handles": [...], "emoji": bool}` from `streaks.services.send_all_context(account)` (`send_handles`, `emoji_only`). No writes.
- `POST /inbox/accounts/<pk>/switch/` with `HX-Request` and form field `inline=1`: `services.select_account`; no `messages.success`; 200, empty body, header `HX-Trigger: {"nyro:account": {"account": pk, "profile": key, "linked": bool, "label": label}}` (built with `json.dumps`). 404 for another user's account (unchanged). Without `inline` the view is unchanged.
Layout (in words):
- **Accounts box** at the top of the dashboard's right column (`.dash-side`), only when the owner has 2 or more accounts: heading "Accounts"; a list with one row per account. A row is a full-width switch button (`aria-label="Use <label>"`, an inline `hx-post` form with `hx-vals='{"inline": "1"}'` and `hx-swap="none"`), showing the initial avatar, the label, a status line (`data-account-status`: "Ready", "Sending 3 of 12", "Reading", "Sent", "Needs sign-in", "Waiting", "Paused") and a progress ring (`data-account-ring`, SVG circle, `aria-hidden="true"`). The account in use is not a button; it shows "In use" in text and `aria-current="true"`. Below the list an "Add account" button (the existing `inbox:account_add` POST form) while under `MAX_ACCOUNTS`. A visually hidden `aria-live="polite"` paragraph (`data-run-all-live`).
- **Dashboard card** (`.pet-cta`): Send now (this account; existing `_send_all.html`) and Read now as today; with 2 or more linked accounts also "Send all" (`data-send-all-accounts`) and "Read all" (`data-read-all-accounts`), and a `<fieldset>` with `<legend>Send all to</legend>` holding one checkbox per linked account (`data-run-all-pick`, `value` = pk, checked by default, label = account label). While a list runs, Send all becomes "Stop all" (`POST /stop`, then the list ends).
- **Progress inside Send now:** while this account's send runs, the button text is "Sending N of M" and a fill (`--fill` CSS variable, percent) grows inside it; the existing `[data-send-progress]` live region stays for announcements. A run of another account shows the button disabled with "Nyro is busy".
- **Streaks page:** with 2 or more accounts, a `<nav aria-label="Accounts">` above the filter tabs with one inline switch button per account (the active one `aria-current="true"`); switching re-fetches `#main`, so one account shows at a time.
Scripts:
- `account-switch.js` (new): on `nyro:account` sets `#autoread` `data-account`, `data-profile`, `data-linked`; dispatches `window` event `nyro:account-changed`; fetches `location.href` with `window.streakNav.fetchPage` and swaps `#main` the way `nav.js` does (`htmx.swap`, `outerHTML`, select `#main`); a null page or an error reloads.
- `autoread.js`: `ACCOUNT`, `PROFILE`, `LAST` become functions reading `#autoread` each time; new `window.nyroReadFor({account, profile}) -> Promise<{ok, kind}>` resolving after the import (or failure); `nyroReadNow` is `nyroReadFor` of the active account. The progress panel shows only the active account's read.
- `send-all.js`: `run` and the saved box carry `account`; new `window.nyroSendFor({account, profile, handles, emoji}) -> Promise<{ok, kind, sent, failed}>` resolving after `finish` recorded the sends.
- `run-all.js` (new): Send all: for each ticked account in order, `GET` its send list, skip with "Nothing to send" when empty, `nyroSendFor`, then the gap. Read all: `nyroReadFor` per linked account; each read asks for a full or quick read exactly as T03's schedule says for that account (and T08's warm window is used when that account's window is ready). Saves `{kind, queue: [pk...], index, paused}` in `localStorage` `nyroRunAll`; on load an unfinished record shows a Resume button, never auto-starts. Polls `GET /status` every 10 s while the dashboard is visible to fill rows from `busy` and the T07 `warm` entries ("Ready" for `state: "ready"`, "Needs sign-in" for `problem: "signin"`).

## 5. Invariants and edge cases
- Never two runs at once; a 409 at any step waits 10 s and tries that account again, at most 3 times, then pauses.
- The send log and imports always go with the account the run was for (`account` in the body; `services.account_named_in` already checks ownership).
- A switch during a list run does not stop it; the new page shows the run's row state.
- Unticking every account disables Send all. One linked account hides the list controls.
- A paused list survives reload as Resume only; a record older than 12 hours is dropped.
- An inline switch to an unlinked account shows its Connect state with no reload.

## 6. Tests (by behaviour name)
`laptop/test_helper_scan.py`: `test_status_busy_names_the_running_profile`, `test_a_background_send_signed_out_has_problem_kind_signin`, `test_chats_not_shown_has_problem_kind_check`, `test_other_problems_have_an_empty_kind`.
`laptop/test_scan.py`, `laptop/test_sender.py`: `test_wait_for_chats_time_out_raises_chats_not_shown`, `test_signed_out_background_send_raises_sign_in_needed`.
`streaks/tests/test_views.py`: `test_send_list_returns_handles_for_own_account`, `test_send_list_of_another_users_account_is_404`, `test_send_list_needs_login`.
`inbox/tests/test_accounts.py`: `test_inline_switch_answers_with_an_event_and_no_reload`, `test_inline_switch_queues_no_message`, `test_plain_switch_is_unchanged`.
`streaks/tests/test_run_all_browser.py` (new, Chromium, fake fetch and clock, like `test_send_only_browser.py`): `test_send_all_runs_ticked_accounts_in_order_with_a_gap`, `test_unticked_accounts_are_skipped`, `test_a_sign_in_problem_pauses_the_rest`, `test_resume_starts_from_the_paused_account`, `test_a_reload_offers_resume_and_sends_nothing`, `test_read_all_imports_each_account_with_its_own_id`, `test_progress_shows_inside_send_now_for_its_own_account_only`, `test_rows_show_busy_and_ready_from_status`, `test_inline_switch_updates_autoread_and_swaps_main`, `test_a_failed_inline_switch_reloads`, `test_live_region_announces_account_boundaries`.
`inbox/tests/test_settings_a11y.py` (or a new a11y test): `test_account_rows_and_checkboxes_have_labels_and_44px_targets`.

## 7. Do-not list
No "run together" switch, no helper-side account queue, no auto-resume, no change to the profile card switch, no schema, CI or dependency change, no ARIA tab pattern (plain buttons with `aria-current`), no user text through `innerHTML`.

## 8. Acceptance criteria
`uv sync --frozen`; `uv run ruff check .`; `uv run ruff format --check .`; `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run` (no changes); `uv run playwright install --with-deps chromium` if missing; `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test` all green with the tests above (browser tests must run, not skip). `HELPER_VERSION` is main's value + 1. ADR, change note, INDEX, component docs, threat model and testing strategy updated. Diff scanned for attribution.
