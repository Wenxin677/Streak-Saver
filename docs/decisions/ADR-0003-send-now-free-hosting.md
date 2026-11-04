# ADR-0003: Send now on a free web service; the schedule waits for a worker
- Status: superseded by [ADR-0010](ADR-0010-remove-server-side-tiktok.md) (Send now runs on the laptop)
- Date: 2026-10-31
## Context
The owner wants to host on Render's free plan. Render has no free background worker (about 7 USD a month), and a free web service sleeps when idle, so nothing can fire at a set time. [ADR-0002](ADR-0002-worker-on-render.md) assumed an always-on worker.
## Decision
- The default way to send is a **Send now** button on the web service. It starts the same job the worker runs (`streaks.services.send_today`) in a background thread and shows progress by polling a `SendRun` row.
- The schedule stays in the code but is off: `SCHEDULE_ENABLED` (default false) shows a "Coming soon" overlay and refuses saves. Owners who pay for a worker set it true and add the worker back to `render.yaml`.
- `render.yaml` has only the free web service; gunicorn runs 1 worker with 4 threads.
- ADR-0002 is **partly superseded**: the worker is optional, not the default. Its reasoning about sleeping services still holds.
## Alternatives considered
- A thread that sends on a timer inside the web process: it sleeps with the service, so it would miss the time.
- An external pinger or Render Cron Job calling an endpoint: more moving parts, and the exact time could not be changed from the site; kept as a future option.
- Doing the work inside the request: takes a minute or more, so the request would time out.
- A task queue (Celery, RQ): a new dependency and a worker again.
## Consequences
- Free to host; the owner must press the button (once a day).
- A run lives in the web process: a restart or an out-of-memory kill ends it; the run is reported failed after 10 minutes (`SendRun`).
- A schema change: the `SendRun` table (approved with this feature).
- Chromium inside the web process on 512 MB is unmeasured; if it is killed, use a bigger plan or a worker.
