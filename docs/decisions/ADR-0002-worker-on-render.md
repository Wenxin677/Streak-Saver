# ADR-0002: An always-on worker does the sending
- Status: accepted, partly superseded by [ADR-0003](ADR-0003-send-now-free-hosting.md) (the worker is now optional)
- Date: 2026-10-30
## Context
The send must happen at a set time. Render's free web service sleeps after 15 minutes without traffic, and the Chromium work is heavy for a request.
## Decision
Two services from one image: a web service for pages, and a worker running `manage.py streak_run` every 60 seconds. They share the database and the encryption key.
## Alternatives considered
- A thread inside the web process: sleeps with it, and Chromium would compete with page requests.
- Render Cron Job once a day: needs the exact time baked into the cron, so the owner's chosen time could not be changed from the site.
## Consequences
- The worker is a paid instance (about 7 USD a month at the starter size, possibly more for memory).
- Locally the same two commands run side by side: `runserver` and `streak_run`.
