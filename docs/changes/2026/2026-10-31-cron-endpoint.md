# Protected cron endpoint for automatic sending on the free plan
- Date: 2026-10-31
- Type: feat
- Related: ADR-0003, changes/2026/2026-10-31-send-now.md
## Problem
The free Render web service sleeps and there is no paid worker, so the daily schedule could not run ("Coming soon"). An outside timer needs a safe way to wake the service and run the due schedules.
## Approach (and alternatives rejected)
- `POST /streaks/cron/run/` (`streaks/cron.py`), CSRF-exempt, no session. Needs `Authorization: Bearer <CRON_SECRET>`, compared with `hmac.compare_digest`.
- `CRON_SECRET` unset or under 32 characters: 404 (one warning logged when set but too short). Missing or wrong header: 403, empty body. GET: 405.
- `SCHEDULE_ENABLED` false: 200 `{"started": false, "reason": "schedule is off"}`.
- Otherwise a daemon thread runs `services.run_all()` inside `one_at_a_time("cron-run", RUN_LOCK_SECONDS)` and closes its DB connection in a `finally`; the response is 202 `{"started": true}` at once. If the lock is held the thread returns. `run_all` applies every rule (enabled schedules, after the set time, once a day, backoff, per-account lock), so calling it often is safe. `cron.launcher` is swappable in tests.
- The response never mentions accounts, chats or errors.
- GitHub Actions workflow `.github/workflows/streak-cron.yml` (every 30 minutes plus manual run, `permissions: {}`, secrets only through `env:`). Every 30 minutes keeps a private repo inside the free Actions minutes. Notes: GitHub may delay scheduled runs, and only runs schedules from the default branch. For tighter timing use cron-job.org (free, every few minutes) with the same URL and header.
- Rejected: a timer thread inside the web process (it sleeps with the service), request-time work (Chromium must not start in a request).
## Setup
1. Generate a secret: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. On Render set `CRON_SECRET` to it and `SCHEDULE_ENABLED=true`.
3. In the GitHub repo add secrets `CRON_SECRET` (same value) and `STREAK_SAVER_URL` (the site address, no trailing slash).
4. Run the "Streak cron" workflow once by hand (Actions, Run workflow) and check it passes.
## Files touched
`streaks/cron.py`, `streaks/urls.py`, `streaks/tests/test_cron.py`, `config/settings.py`, `templates/streaks/schedule.html` (copy only), `.github/workflows/streak-cron.yml`.
## Verification
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: 117 tests pass, including the new `test_cron.py` (404/403/405, schedule off, 202 and one launch, held lock, CSRF enforced client, no account data, end-to-end send through `run_all` on the fake adapter).
- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- Not verified: the workflow on GitHub, a real Render deploy, a wake-up from sleep (the first call may time out while the service starts; the next run catches up).
## Follow-ups
A cold start can exceed the 120 s `curl` limit; retries cover most cases.
## Docs to update after merge
- `.env.example`, `README.md`, `render.yaml`: new env var `CRON_SECRET` (secret, at least 32 characters; enables `POST /streaks/cron/run/`; unset means the endpoint is 404). Mention `SCHEDULE_ENABLED=true` is also needed.
- `docs/security/` threat model, new row: endpoint `POST /streaks/cron/run/` (unauthenticated, CSRF-exempt). Threat: anyone triggering sends or load. Mitigations: bearer secret of at least 32 characters compared in constant time; 404 when unset; empty 403 body; response carries no account data; one run at a time through the `cron-run` lock; `run_all` rules cap sends to once per day per chat. Residual: a leaked secret can only start a rule-bound run, never send extra messages.
- `docs/architecture/`: add `streaks/cron.py` (cron endpoint and thread starter) and the GitHub Actions timer to the streaks and deployment pages.
- `docs/backlog.md`: close "Send at a set time on the free plan (an external pinger or cron hitting a protected endpoint)".
