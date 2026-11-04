# Remove the cookie / saved-session flow, keep only the browser login on the laptop
- Date: 2026-11-04
- Type: refactor
- Related: ADR-0010, ADR-0004, ADR-0009

## Problem
Two ways to reach TikTok existed: a stored login (pasted or uploaded `sessionid`) driving a headless browser on the server, and the laptop helper where the owner signs in in a normal browser window. TikTok kept signing the server browser out, the cookie form was already off the Settings page, and the owner wants only the browser-login way.

## Approach (and alternatives rejected)
Deleted the whole server-side path and everything that existed only for it; see [ADR-0010](../../decisions/ADR-0010-remove-server-side-tiktok.md). Hiding the UI and leaving the code was rejected by the owner. Kept everything the laptop way uses: Connect (scan), the chat import, the picker, Send now from the laptop, the send log, pause, the send settings, Telegram alerts for a lost streak and a chat failing 3 times, and `selectors.py` (shipped to the laptop).

- Removed: `inbox/cookies.py`, `inbox/forms.py`, `inbox/checks.py`, `inbox/adapters/browser.py` and `fake.py`, `tiktok_login` and `tiktok_snapshot`, `streaks/runs.py`, `streaks/cron.py`, `streak_run`, `core/crypto.py`, `.github/workflows/streak-cron.yml`, the account card, check panel and send panel templates, the routes `inbox/tiktok/test|disconnect`, `inbox/check`, `streaks/send-now`, `streaks/cron/run`, the settings `FIELD_ENCRYPTION_KEY`, `TIKTOK_ADAPTER`, `SCHEDULE_ENABLED`, `CRON_SECRET`, and the Telegram "account error" alert.
- Migration `inbox/0005_drop_tiktokaccount_session` drops the column, so any saved cookie is deleted from the database. `TikTokAccount.is_connected` and `needs_reconnect` are gone; `linked` means the laptop read the chats once.
- `streaks.services` keeps `pending` (no freshness rule any more), `send_all_context`, `record_laptop_sends`, `schedule_for`, `local_now`.
- Tests: the tests of removed features were deleted (398 to 271 tests); new tests cover the pending rules, the send log, "no session field" and "removed routes answer 404". Chats in tests are seeded with `inbox/tests/helpers.py::seed`.
- Docs, README, `.env.example`, `render.yaml`, `build.sh` and the Dockerfile comments updated.

## Files touched
See the commit. Deploy config: `render.yaml`, `.env.example`, `build.sh`, `Dockerfile` (comments only).

## Verification (commands run + results)
- Before: 398 tests OK. After: `DEBUG=1 uv run python manage.py test` Ran 271 tests, OK.
- `uv run ruff check .` and `uv run ruff format --check .` clean; `makemigrations --check --dry-run` reports no changes.
- Not verified: the migration on a Postgres database with a saved session in it, a Render deploy, and anything against the real TikTok.

## Follow-ups
Left alone on purpose, each listed in the backlog: the unused `SendRun` table and `Schedule.enabled/send_time/last_done_day`, `cryptography` in the lock file and the Playwright Dockerfile image, `TIKTOK_ADAPTER: fake` in `ci.yml`. Env vars and GitHub secrets that are no longer used (`FIELD_ENCRYPTION_KEY`, `CRON_SECRET`, `STREAK_SAVER_URL`) can be deleted from Render and GitHub by the owner.
