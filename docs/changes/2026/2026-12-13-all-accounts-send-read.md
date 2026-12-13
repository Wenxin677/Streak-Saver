# Send and read all accounts from the dashboard
- Date: 2026-12-13
- Type: feat
- Related: ADR-0018, plans/chat-read-speed/T09-all-accounts-send-read.md

## Problem
With several linked accounts the owner had to switch to each one (a page reload) and press Send now or Read now by hand, and could not see the other accounts' state.

## Approach (and alternatives rejected)
- The page drives the list one helper call at a time (`assets/js/run-all.js`): Send all and Read all go through the ticked or linked accounts, the account in use first then by `pk`, 5 s apart. The helper has no list. A busy answer is retried 3 times, 10 s apart, then the list pauses. A `signin` or `check` result (or any other error) pauses it; Resume is by hand only. "Stop all" calls `POST /stop`. The list is kept in `localStorage` `nyroRunAll` for 12 hours and a reload offers Resume, never starts.
- Dashboard: an Accounts box in the right column (drawn with 2 or more accounts): one row per account with a status line (Ready, Sending N of M, Reading, Sent, Needs sign-in, Waiting, Paused, Not connected), a progress ring, an inline switch button, "In use" on the active one, and Add account under the cap. The `.pet-cta` card gains a "Send all to" checkbox per linked account (all ticked), Send all, Read all and Resume; the controls are hidden when fewer than 2 linked accounts have a checkbox. A polite live region announces account boundaries and pauses. Progress also shows inside Send now ("Sending N of M" with a fill).
- Streaks page: with 2 or more accounts a row of account tabs above the filter tabs switches the account in place.
- Inline switch: `POST /inbox/accounts/<pk>/switch/` with `HX-Request` and `inline=1` answers with an `HX-Trigger` event `nyro:account` and no message; `account-switch.js` updates `#autoread` and re-fetches `#main`; any failure reloads. The profile card's switch is unchanged (backlog).
- New `GET /streaks/send-list/<pk>/` (login only, own accounts only, read-only, never cached) gives the handles for an account when its turn comes.
- Helper (version 36): `/status` `busy` (`{kind, profile}` or `null`); `/result` and `GET /scan` `problem_kind` (`signin`, `check`, `""`); `scan.ChatsNotShown` (new) and the existing `scan.SignInNeeded` (now raised by a signed-out background send) are `ScanError` subclasses with the old texts.
- `nyroSendFor` and `nyroReadFor` resolve `{ok, kind}` with kind `""`, `signin`, `check`, `busy`, `stopped` or `error`.
- Skew: with a helper below 36 the rows show "Nyro is busy" and any problem text counts as `check` (the list pauses, the safe side).
- Rejected: a helper-side account queue, running accounts together (left out on purpose), auto-resume, and changing the profile card's switch.

## Files touched
- Helper: `laptop/helper.py` (`HELPER_VERSION` 36, `_busy`, `problem_kind`, `_failed`), `laptop/scan.py` (`ChatsNotShown`), `laptop/sender.py` (`SignInNeeded` in `send_on_page`).
- Server: `streaks/views.py` (`send_list`, `home` adds `accounts`, `max_accounts`), `streaks/urls.py`, `inbox/views.py` (`account_switch` inline mode, `inbox` adds `accounts`, `max_accounts`).
- Templates: `templates/streaks/_accounts.html` (new), `templates/streaks/dashboard.html`, `templates/inbox/inbox.html`, `templates/base.html`.
- Scripts and styles: `assets/js/run-all.js` (new), `assets/js/account-switch.js` (new), `assets/js/autoread.js`, `assets/js/send-all.js`, `assets/js/warm.js` (starts once an inline switch makes the page's account linked), `assets/js/nav.js` (`streakNav.swapMain`), `assets/css/app.css`.
- Tests: `laptop/test_helper_scan.py`, `laptop/test_helper.py`, `laptop/test_scan.py`, `laptop/test_sender.py`, `streaks/tests/test_views.py`, `inbox/tests/test_accounts.py`, `inbox/tests/test_accounts_a11y.py` (new), `streaks/tests/test_run_all_browser.py` (new), `streaks/tests/test_account_switch_browser.py` (new). Names in [testing/strategy.md](../../testing/strategy.md).
- Docs: ADR-0018, `docs/architecture/components/laptop-bot.md`, `streaks.md`, `inbox.md`, `docs/security/threat-model.md` (T20), `docs/testing/strategy.md`, `docs/backlog.md`, `docs/INDEX.md`, the plan README and T09 status.

## Verification (commands run + results)
- The docs writer ran no commands; the build and test results (ruff, migration check, the test suite) belong to the PR.
- Unverified against the real site: several real accounts sent from one laptop in a row; TikTok's reaction (rate limit, captcha, sign-out) is unknown; no real helper run; the layout was not seen on real laptops. The browser tests use a fake `fetch` and fake helper answers.

## Follow-ups
- Owner: try Send all and Read all with two accounts you can afford to lose, and report what TikTok does.
- Backlog: "Profile card account switch without a reload"; "Run accounts together (owner switch)".
