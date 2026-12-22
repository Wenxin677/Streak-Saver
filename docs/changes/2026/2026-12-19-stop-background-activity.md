# Dashboard: Stop background activity
- Date: 2026-12-19
- Type: feature

## Problem
The hidden TikTok window the laptop helper keeps ready could only be closed from the Settings switch. The owner wanted a way to close it from the dashboard and keep it closed.

## Approach (and alternatives rejected)
- A "Background" box in the dashboard's right column (linked account, browser paired with the helper) with one button. Stop sets `localStorage` `nyroWarm` to `off` and fires `nyro:warm` `{on: false}`, which `warm.js` turns into `POST /warm/close` (all windows) and no more heartbeats. Start sets it to `on` and fires `{on: true}`, which sends a heartbeat at once.
- It uses the same key and event as the Settings switch, so the two stay in step. `warm.js`, `settings.js` and the helper are unchanged.
- The click is delegated and the box is drawn again after a page swap, like `run-all.js`.
- Rejected: a new helper endpoint (not needed); stopping a running read or send (this button only closes background windows).

## Files touched
- `assets/js/bg-stop.js` (new), `templates/base.html`, `templates/streaks/dashboard.html`, `assets/css/app.css`, `inbox/tests/test_bg_stop.py` (new).

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox.tests.test_bg_stop inbox.tests.test_warm_beat`: 30 tests, OK (real Chromium, fake fetch).
- `uv run ruff check` and `ruff format --check` on the new test file: clean.
- Not seen on the real site or against a real helper.
