# Send two accounts together
- Date: 2026-12-14
- Type: feat
- Related: ADR-0019, ADR-0018

## Problem
Send all sent the linked accounts one after the other, so two accounts took twice as long. The owner asked for two accounts at the same time. Splitting one account into several windows was considered and not built.

## Approach (and alternatives rejected)
- Helper (version 37): `POST /run` takes an optional `together` bool; a together run may overlap together runs of other profiles, at most `MAX_TOGETHER` = 2 (409 otherwise, and 409 with a read, an update, an exclusive send or the same profile). `POST /stop` takes an optional `{"profile": key}` body; no body stops everything. `GET /status` adds `can_send_together`, `max_together` and `runs[]` (running and up to `MAX_DONE` = 5 done entries with their id); `POST /run` answers 202 with `run`. Run state is per profile (`HelperCore._runs`, `_done`, `Run` with its own stop Event).
- Send times: `sender` writes `out["times"]` (`open_ms`, `pause_ms`, `scroll_ms`, `chat_ms` median, `total_ms`, `passes`); the helper keeps known keys with whole numbers (`clean_send_times`), returns them as `stats.times` and logs one numbers-only line.
- Page: `send-all.js` `startTogether` (one job per account, found in `runs` by id, own send log, no toast, `sessionStorage` `sendRunsTogether` for reloads); `run-all.js` runs 2 accounts at once for Send all when the helper reports `can_send_together` and `localStorage` `nyroRunTogether` is not `"off"` (no button for it yet). The second account starts 5 s after the first.
- Rejected: several windows for one account (owner decision; it raises one account's send rate, and every way to get the windows is unsafe or a large rewrite), a helper queue, an overlap with no opt-in flag. Reasons in [ADR-0019](../../decisions/ADR-0019-send-two-accounts-together.md).

## Files touched
- `laptop/helper.py` (`HELPER_VERSION` 37, `Run`, `_runs`, `_done`, `_run_seq`, `_send_running`, `_run`, `_stop_run`, `_status`, `_work`, `_work_handles`, `clean_send_times`), `laptop/sender.py` (`out["times"]`).
- `assets/js/send-all.js`, `assets/js/run-all.js`.
- Tests: `laptop/test_helper_scan.py` (`TogetherTests`, `SendTimesTests`), `laptop/test_sender.py`, `streaks/tests/test_run_all_browser.py` (`TogetherTests`), `streaks/tests/test_account_switch_browser.py` (`TogetherSendForTests`). Names in [testing/strategy.md](../../testing/strategy.md).
- Docs: ADR-0019, ADR-0018 (status), `docs/architecture/components/laptop-bot.md`, `streaks.md`, `docs/security/threat-model.md`, `docs/testing/strategy.md`, `docs/backlog.md`, `docs/INDEX.md`.
- No template, CSS, server view, model, dependency or CI change.

## Verification (commands run + results)
- The docs writer ran no commands; build and test results belong to the PR.
- **Unverified against the real site: how TikTok reacts to two accounts sending at once from one laptop and one network (rate limit, captcha, sign-out), the real time saved, real memory of two or three browsers, whether two off-screen windows both run at full speed, and real send times.** The tests use fakes (a held fake send, a fake pool, real Chromium with a fake `fetch`).

## Follow-ups
- Owner: update Nyro, run Send all with two accounts you can afford to lose, check a few chats in the TikTok app, read the two "Nyro sent" lines and the send times in `helper.log`, and watch memory once.
- Backlog: "Several windows per account"; a button for `nyroRunTogether`.
