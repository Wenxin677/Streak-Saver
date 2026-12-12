# T07: Warm windows for all accounts

- Status: planned, not started
- Depends on: T06 merged; idea 7, decision 5
- Branch: `feat/warm-all-accounts`; one PR
- Unverified: TikTok has not been tested with several accounts signed in at once on one laptop, each in its own hidden browser. It may notice, rate-limit or ask for a captcha. Starts are staggered and the number of windows is capped to keep that risk and the memory use small. Window memory figures below are estimates, not measurements.

## 1. Goal and out of scope
Keep one hidden window per linked account, each in its own profile folder (`helper.profile_dir(key)`), within a cap, so Read now and Send now are fast for any account. Plugged in: all linked accounts. On battery: only the account in use, unless the owner turns on "Keep all accounts ready on battery". Below 20% battery: none (T06).
Out of scope: running reads or sends for several accounts (T09), the per-account rows on the dashboard (T09), quick reads (T08).

## 2. Decisions made
- **Cap `MAX_WARM_WINDOWS = 3`.** Each `launch_persistent_context` is a separate browser with its own processes (a user-data folder cannot share a browser). Estimate: a Chromium browser with TikTok's Messages page open is roughly 300 to 600 MB (browser, GPU, network and renderer processes). Three windows is about 1 to 2 GB; five would be 1.5 to 3 GB on top of the owner's own browser, too much for an 8 GB laptop. The account in use always gets a slot; the other slots go to the other linked accounts in the order the site sends them. Estimate unverified: the change note asks the owner to check the memory use once in Activity Monitor or Task Manager.
- **One at a time, with gaps.** At most one window is opening at any moment; the next open starts `OPEN_GAP_S = 20` s after the previous one became ready or failed. Closes also go one per tick with `CLOSE_GAP_S = 3` s between. Closes come before opens (stay under the cap). The account in use is always opened first.
- **The site sends which accounts exist; the helper decides which are warm.** The beat carries `accounts` (profile keys of linked accounts, the active one first) and `all_on_battery`. The helper computes the wanted list from the policy (T06), the cap and these two values.
- **A problem stays with its account.** A window whose open finds the account signed out (`problem: "signin"`) or no chat rows within `OPEN_WAIT_S` while signed in (`problem: "check"`, possibly a captcha; TikTok's captcha markup is not known, so it is not detected directly) is closed and listed with its problem. That profile is not reopened until a cold read or send of it succeeds (`pool.clear_problem`, from T05). Other accounts carry on.
- **Account list on the page:** the context processor adds `nyro_accounts` (linked accounts only: `{"account": pk, "profile": key, "label": label}`), written with `json_script` id `nyro-accounts` in `templates/base.html`. Labels are owner text; `json_script` escapes them and the script uses `textContent` only.
- **Settings choice** "Keep all accounts ready on battery", default off, `localStorage` key `nyroWarmAllOnBattery`.
- No new endpoint, no new 409: the T05 rules hold for every window (no open while any run is going; never close a busy window).
- `HELPER_VERSION` = main's value + 1. Skew: a T05/T06 helper ignores `accounts` and `all_on_battery` and keeps only the active account warm.

## 3. Steps in order
1. `laptop/warm.py`: `WarmPool` keeps a dict `profile -> WarmWindow`; add `wanted()` and the one-step-per-tick scheduler; `beat` takes `accounts` and `all_on_battery`.
2. `laptop/helper.py`: validate the two new keys in `/warm`; pass them on.
3. `accounts/context_processors.py` `nav_section`: add `nyro_accounts`. `templates/base.html`: `{{ nyro_accounts|json_script:"nyro-accounts" }}` next to `#autoread`.
4. `assets/js/warm.js`: send `accounts` and `all_on_battery`; show a problem toast once per page per account.
5. Settings checkbox in `templates/inbox/connection.html` (below the power mode) and `assets/js/settings.js` (saves, dispatches `nyro:power` so a beat goes at once).
6. Tests, then docs: amend the T05 ADR with "Several windows" (cap, stagger, memory reasoning); change note `docs/changes/2026/<date>-warm-all-accounts.md`; `docs/INDEX.md`; `laptop-bot.md`; `threat-model.md` T16 (one row update: more windows, same checks); `docs/testing/strategy.md` (several accounts at once: cannot be tested without real accounts).

## 4. Interfaces
`laptop/warm.py`:
- `MAX_WARM_WINDOWS = 3`, `MAX_WARM_ACCOUNTS = 5` (mirrors `inbox.services.MAX_ACCOUNTS`), `OPEN_GAP_S = 20`, `CLOSE_WAIT_S` unchanged, `CLOSE_GAP_S = 3`.
- `WarmPool.beat(profile, *, power=None, mode="auto", accounts=None, all_on_battery=False) -> list[dict]`. `accounts=None` means `[profile]`.
- `WarmPool.wanted() -> list[str]`: empty if `not policy.keep_warm`; else `[active]` plus, when `policy.full_power` (T06) or `all_on_battery`, the other accounts in order; profiles with a problem left out; cut to `MAX_WARM_WINDOWS` with the active one kept.
- `WarmPool.tick()`: (1) idle close of every window per the policy (unchanged rule, the idle clock is the pool's last beat, shared by all windows); (2) if any window is not wanted and not busy, close one (respect `CLOSE_GAP_S`); (3) else if nothing is opening, nothing is running (`is_busy()`), the gap has passed and a wanted profile has no window, open the first such one.
- `WarmPool.state()` lists every window and every profile with a problem.
`laptop/helper.py` `/warm` body additions:
- `accounts`: missing or a list of at most `MAX_WARM_ACCOUNTS` items, each passing `clean_profile` (the empty string is the first account). Repeats are dropped. If the list does not hold `profile`, `profile` is put first. Anything else: 400 `{"error": "accounts must be a short list of profile keys."}`.
- `all_on_battery`: missing or a bool; else 400.
- The body cap stays `WARM_MAX_BODY = 1024` (5 keys of 16 characters fit easily).
- Logged: `"Nyro warm windows: N open"` when the count changes; never keys or labels.
`accounts/context_processors.py` `nav_section` adds `"nyro_accounts": [{"account": a.pk, "profile": a.profile, "label": a.label} for a in owner_accounts(request) if a.linked]` (an empty list when signed out, like the other keys).
`assets/js/warm.js`: `accounts` = the profiles from `#nyro-accounts`, the active `#autoread` `data-profile` first. A `warm` entry with `problem` for a profile shows one toast per page load: "Nyro could not keep <label> ready: TikTok wants you to sign in again. Use that account, then press Read chats on Settings." (`signin`) or "... TikTok did not show the chats. Open that account and check TikTok." (`check`), via `window.showToast`.
Settings markup: `<input type="checkbox" class="set-check-box" id="warm-all-toggle">` (unchecked by default) with label "Keep all accounts ready on battery" and meta "Plugged in, Nyro keeps up to 3 accounts ready. On battery only the account in use, unless this is on. Saved in this browser."

## 5. Invariants and edge cases
- Never more than `MAX_WARM_WINDOWS` windows open, opening or closing in total; never two opening at once.
- Never two things on one profile folder (T05 rules per profile); a send for account B while A's window opens waits for its own window or takes the cold path, never A's.
- A busy window is never closed, even when no longer wanted; it closes after its job.
- Unplugging: the next beat's policy makes the others unwanted; they close one per tick, the active one stays (idle 180 s).
- Owner removes an account: it drops out of `accounts`; its window closes at a tick. Adds one: not linked until its first Connect, so not warmed.
- Only one linked account: identical to T06.
- A profile with a problem never blocks the others, and is listed so the site can tell the owner which one.
- `accounts` with 6 items, a bad key or a non-list: 400, nothing changes.

## 6. Tests (by behaviour name)
`laptop/test_warm.py`: `test_plugged_in_warms_every_linked_account_up_to_the_cap`, `test_the_account_in_use_always_gets_a_slot`, `test_on_battery_only_the_account_in_use_is_warm`, `test_all_on_battery_warms_the_others_on_battery`, `test_low_battery_warms_none_even_with_all_on_battery`, `test_windows_open_one_at_a_time_with_a_gap`, `test_windows_close_one_at_a_time`, `test_closes_come_before_opens`, `test_no_window_opens_while_a_run_is_going`, `test_a_signed_out_account_is_closed_and_the_others_stay`, `test_a_check_problem_stays_with_its_account_until_cleared`, `test_an_unwanted_busy_window_closes_after_its_job`.
`laptop/test_helper_scan.py`: `test_warm_accounts_must_be_a_short_list_of_keys`, `test_warm_accounts_put_the_active_profile_first`, `test_warm_all_on_battery_must_be_a_bool`, `test_send_for_one_account_uses_its_own_window`.
`accounts/tests/test_accounts.py`: `test_nyro_accounts_lists_linked_accounts_only`, `test_nyro_accounts_label_is_escaped_in_json_script`.
`inbox/tests/test_warm_beat.py`: `test_the_beat_lists_accounts_active_first`, `test_a_problem_toast_names_the_account_once`, `test_all_on_battery_is_sent_from_settings`.

## 7. Do-not list
No cap above 3 without the owner's say, no parallel starts, no new endpoint, no schema or CI change, no dependency. Do not warm unlinked accounts. Do not try to detect captchas by guessing markup. Do not start any read or send for a non-active account here.

## 8. Acceptance criteria
`uv sync --frozen`; `uv run ruff check .`; `uv run ruff format --check .`; `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run` (no changes); `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test` all green with the tests above. `HELPER_VERSION` is main's value + 1. The ADR has the memory reasoning and says "several accounts at once is untested on TikTok"; change note, INDEX and laptop-bot.md updated. Diff scanned for attribution.
