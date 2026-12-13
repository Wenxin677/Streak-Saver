# Faster chat read: plan and task order

- Status: approved by the owner; T02 done, T03 merged, T04 built (PR pending), T05 built (PR pending), T06 built (PR pending), T07 built (PR pending), T08 built (PR pending), T09 built (PR pending)
- Last updated: 2026-12-13

Nothing below is verified against the real TikTok site. No real read has been timed. Every number is an estimate from the waits in `laptop/scan.py`.

## Goal
Make Nyro's chat read and Read now much faster without risking the TikTok accounts, and keep every account ready. Out of scope: reading TikTok's own list data, blocking video or fonts, reusing Send's pass as a read (all rejected by the owner).

## Approved decisions (do not reopen)
1. **Timing log.** Time per phase goes into the read stats and shows on the Settings page.
2. **Quick read on site open.** Stops only after about 10 chats in a row match what is stored exactly, and only after every streak chat has been seen. A partial-read flag means a quick read never hides a chat and never counts a miss. The read details say it was a quick read. A full read runs on any oddity, on Connect, Read chats, an account switch, the first read of each day, and when the last full read is over 3 days old. After every full read a compare check records what a quick read would have missed (new, renamed or moved streak chats) and shows the count on Settings; it changes and hides nothing and there is no automatic fallback.
3. **Warm window (one account).** The hidden window stays open while the site tab is visible and active. The tab sends a heartbeat about every 30 s. The helper keeps the idle clock and closes the window with a plain close (no freeze step) after about 10 minutes plugged in, about 3 minutes on battery. It never closes during a read or send. Nyro starts waking the window when the owner returns to the site tab. The window reloads when stale.
4. **Power-aware.** Settings power mode: Automatic (default), Always full, Always minimized. Plugged in is the full warm window. On battery the light top refresh is off and the idle close is 3 minutes. On battery below 20% no warm window is kept and one starts on demand; this rule still applies in Always full. If the battery cannot be read, act as if plugged in. The idle times are fixed, not a setting.
5. **Warm all accounts.** One hidden window per linked account, each with its own profile folder. Plugged in: all accounts. On battery: only the account in use. A Settings choice warms all accounts on battery. A cap on windows.
6. **Fast Read now in the warm window.** The whole list is read once when the window opens and kept in Nyro's memory; Read now re-reads only the newest rows; a light event-driven top refresh runs while the owner is on the site and only when plugged in. Only a full read can hide or remove chats (same two-miss rule for streak chats as today); quick reads and the top refresh never remove anything.
7. **Send or read all accounts.** One after the other only (the "run together" switch is left out until the owner has tested it with accounts they can afford to lose). Design: account selector in the right column that switches accounts with no page reload; each account row shows its own live status and a progress ring; the dashboard card has Send now (this account) and Send all with a checkbox per account (all ticked by default); Read now per account and Read all; an Add account button in the Accounts box; the Streaks page uses tabs, one account at a time; progress shows inside the Send now button; pause all runs on a captcha or sign-out.

## Tasks (one task = one PR, strictly in this order)
| Task | File | Idea | Depends on |
|---|---|---|---|
| T01 | [T01-timing-log.md](T01-timing-log.md) | 1 | none |
| T02 | [T02-partial-read-server.md](T02-partial-read-server.md) | 3, server half | T01 |
| T03 | [T03-quick-read.md](T03-quick-read.md) | 3, helper and schedule | T02 |
| T04 | [T04-compare-check.md](T04-compare-check.md) | 3, compare check | T03 |
| T05 | [T05-warm-window.md](T05-warm-window.md) | 6 | T04 |
| T06 | [T06-power-aware.md](T06-power-aware.md) | 10 | T05 |
| T07 | [T07-warm-all-accounts.md](T07-warm-all-accounts.md) | 7 | T06 |
| T08 | [T08-fast-read-now.md](T08-fast-read-now.md) | 9 | T07 |
| T09 | [T09-all-accounts-send-read.md](T09-all-accounts-send-read.md) | 8 | T08 |

Each PR is merged before the next task starts (the tasks that change the helper bump `HELPER_VERSION` and all of them edit the same docs, so they cannot run side by side).

## Owner decisions taken for the plans
- T04's compare count is kept in this browser's storage; a database field and migration are not approved. If a builder believes one is needed, stop and report.
- Read now and the chat-not-found pop-up are always full reads; only the automatic read on site open can be quick (until T08). T08 then makes Read now a quick read when that account's warm window is ready (README decision 6).
- Warm windows are capped at 3 (T07), an unmeasured memory estimate; the owner may change the number later.
- The warm window defaults to on (T05).

## Rules for every task
- Read the root rules file, [docs/INDEX.md](../../INDEX.md), [workflow.md](../../rules/workflow.md), [subagents.md](../../rules/subagents.md), [git.md](../../rules/git.md) and [definition-of-done.md](../../rules/definition-of-done.md) first.
- The owner approved, for all tasks: changes to the helper's public API, per-account runs, and the server import (`_drop_missing`), with an ADR, a `HELPER_VERSION` bump (one above main's value) when the helper's code changes (T02 changes the site only and does not bump), and docs. No new dependency, no CI change, no schema change unless the task file says so and names the migration; otherwise stop and escalate.
- **Skew rule.** The site deploys on merge; the owner's helper updates by one click. The site must work with an older helper (check `/status` `version` before using anything new, as the profile key does) and a new helper must work with the older site.
- Every new helper endpoint keeps the same token, `Origin` and loopback `Host` checks, a body cap, and 409 while a conflicting run is going. No secret, session or token is logged.
- Never close or touch a window during a read or send. Never run two things against one profile folder at once.
- Docs in the same PR: an ADR when the task file says so, a change note under `docs/changes/2026/`, `docs/INDEX.md`, the component doc (`docs/architecture/components/laptop-bot.md`), and `docs/testing/strategy.md` when tests change. Say "Unverified against the real site" wherever it applies.
- No authorship or tool attribution anywhere in a diff, commit, PR text, branch name or doc. Commit as `Cyzie <huangwenxin2323@gmail.com>` with `git -c user.name="Cyzie" -c user.email="huangwenxin2323@gmail.com" commit`. Conventional Commits.
- Branch names: `feat/<slug>` or `docs/<slug>`.

## How one task runs (roles from subagents.md)
1. The orchestrator branches from the latest `main` and reads the task file. If the file is unclear or missing a step, stop and report; do not guess.
2. Builders implement the steps in order; scouts do read-only lookups; the code reviewer reviews the diff against the task file (the security engineer too for any helper API change). At most two rework rounds, then stop and report.
3. Run what CI runs, with the real output: `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`, `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run`, `uv run playwright install --with-deps chromium` (if missing), `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`.
4. Scan the diff and commit message for attribution, then commit, push and open the PR.
5. When the PR checks are green, merge it (merge commit, as the history does). If the checks fail twice after fixes, stop, leave the PR open and report. Never skip, delete or weaken a failing test.
6. After the merge, confirm `main` is still green, then start the next task as a new session with the prompt "Run task Tnn of docs/plans/chat-read-speed/README.md" and report to the session that started this one. After T09, report the final summary.
