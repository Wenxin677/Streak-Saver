# Warm windows for all linked accounts
- Date: 2026-12-13
- Type: feat
- Related: ADR-0017 (Several windows section), plans/chat-read-speed/T07-warm-all-accounts.md

## Problem
Only the account in use had a hidden TikTok window, so Read now and Send now for any other account still paid the browser launch.

## Approach (and alternatives rejected)
- `WarmPool` (`laptop/warm.py`) keeps one `WarmWindow` per wanted profile, up to `MAX_WARM_WINDOWS` = 3. `WarmPool.wanted()` lists the account in use first, then the other linked accounts in the order the site sent them.
- Plugged in: all linked accounts up to the cap. On battery: only the account in use, unless "Keep all accounts ready on battery" is on. Always save battery acts as battery. An unreadable battery acts as plugged in only for Automatic and Always full. Below 20%: none.
- One open at a time. After any open became ready or failed, the next open waits `OPEN_GAP_S` = 20 s; only the first open since start is immediate. Closes go one per tick, `CLOSE_GAP_S` = 3 s apart, before any open. A busy window, or one with a queued job, is never closed; it closes later.
- A signed-out account or one with no chat rows (possibly a captcha; captcha markup is not known, so it is not detected directly) is left out until a cold read or send of it succeeds. The other accounts carry on.
- The site writes the linked accounts into the page (`nyro_accounts`, `json_script` id `nyro-accounts`) and `assets/js/warm.js` sends them with each beat.
- New `POST /warm` keys:
  - `accounts`: missing, or a list of at most 5 profile keys, each valid for `clean_profile`. Repeats are dropped and `profile` is put first. Anything else is a 400: "accounts must be a short list of profile keys."
  - `all_on_battery`: missing or a bool. Otherwise a 400: "all_on_battery must be true or false."
  - A bad value changes nothing. The 1 KB body cap is unchanged.
- Settings, Advanced card: checkbox "Keep all accounts ready on battery" (`#warm-all-toggle`, default off, `localStorage` key `nyroWarmAllOnBattery`); changing it sends a beat at once through the `nyro:power` event.
- Problem toasts, once per account per page load: "Nyro could not keep <label> ready: TikTok wants you to sign in again. Use that account, then press Read chats on Settings." and "Nyro could not keep <label> ready: TikTok did not show the chats. Open that account and check TikTok."
- The Settings switch "Keep TikTok ready" off now sends `POST /warm/close` with no profile, which closes every window.
- The helper logs "Nyro warm windows: N open" when the count changes; never keys or labels.
- `HELPER_VERSION` is 34. Skew: an older helper ignores the new keys and keeps only the account in use; a new helper with an older site gets no `accounts` and does the same.
- Rejected: a cap above 3, opening windows in parallel, warming unlinked accounts, guessing captcha markup.

## Files touched
- `laptop/warm.py` (`MAX_WARM_WINDOWS`, `MAX_WARM_ACCOUNTS`, `OPEN_GAP_S`, `CLOSE_GAP_S`, `WarmPool.wanted`, `WarmPool.tick`, `WarmPool.beat`), `laptop/helper.py` (`/warm` handler, `_warm_accounts`, `HELPER_VERSION`)
- `accounts/context_processors.py` (`nyro_accounts`), `templates/base.html`, `templates/inbox/connection.html`, `assets/js/warm.js`, `assets/js/settings.js`
- Tests: `laptop/test_warm.py` (`SeveralTests`), `laptop/test_helper_scan.py`, `accounts/tests/test_accounts.py` (`NyroAccountsTests`), `inbox/tests/test_warm_beat.py` (`WarmAccountsTests`)
- Docs: ADR-0017, `docs/architecture/components/laptop-bot.md`, `docs/security/threat-model.md` (T16), `docs/testing/strategy.md`, `docs/INDEX.md`, the plan README and T07 status

## Verification (commands run + results)
- Tests added: see the files above. The docs writer ran no commands; the build and test results belong to the PR.
- Several accounts at once is untested on TikTok. Unverified against the real site: all of it; no real TikTok page was used. The memory figure (300 to 600 MB per window, 1 to 2 GB for three) is an estimate, not a measurement.

## Follow-ups
- Owner: check memory use once in Activity Monitor (macOS) or Task Manager (Windows) with 2 to 3 accounts linked and plugged in, and tell us the figure.
- Owner: watch whether TikTok asks for a captcha or signs an account out while several accounts are kept open.
- T08 (quick reads in the window), T09 (reads and sends for several accounts).
