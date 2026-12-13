# Power-aware warm window
- Date: 2026-12-12
- Type: feat
- Related: ADR-0017 (Power section), plans/chat-read-speed/T06-power-aware.md

## Problem
The hidden TikTok window stayed open for 10 minutes whatever the laptop's power state, which costs battery and memory on a laptop that is not plugged in.

## Approach (and alternatives rejected)
- The site reports the battery (`charging`, `level`) and the owner's power mode with each `POST /warm` heartbeat (`assets/js/warm.js`). The helper decides: `warm.policy_for(mode, charging, level)` returns a `Policy` (`keep_warm`, `full_power`, `idle_s`, `top_refresh`).
- Plugged in (or unreadable in Automatic and Always full): idle close 600 s, top refresh allowed. On battery: 180 s, top refresh off. On battery below 20%: no warm window kept (applies even in Always full). Always full uses the plugged-in rules; Always save battery uses the battery rules even when plugged in; charging at any level is plugged in.
- Mode is in this browser's `localStorage` key `nyroPowerMode` (`auto`, `full`, `min`). Settings, Advanced card: radio group "Power use" (Automatic, Always full, Always save battery).
- `POST /warm` takes additive keys `power` and `mode`; an invalid one is a 400 for the whole beat. The 200 answer adds `policy`. The battery level is never logged.
- Skew: a T05 helper ignores the new keys (10-minute rule); a T06 helper with a T05 site acts as plugged in, `auto`.
- A window with a job queued or running, including one still opening, is not closed for power until the job ends: `WarmWindow.pending` counts jobs, and `WarmWindow.close_if_idle` checks it and closes under one lock. `WarmPool.beat_with_policy` returns the window list and the policy computed in the same beat.
- `HELPER_VERSION` is 33.
- Rejected: idle times as a setting, the policy computed in the page, the mode stored on the server or in a helper file.
- The battery API exists only in Chromium browsers (Chrome, Edge); elsewhere the battery is unreadable and counts as plugged in, except in Always save battery, which acts as on battery.

## Files touched
- `laptop/warm.py` (`Policy`, `policy_for`, `MODES`, `IDLE_BATTERY_S`, `LOW_BATTERY`, `WarmPool.beat`, `WarmPool.beat_with_policy`, `WarmPool.policy`, `WarmWindow.pending`, `WarmWindow.close_if_idle`, `tick()`), `laptop/helper.py` (`/warm` handler, `HELPER_VERSION`)
- `assets/js/warm.js`, `assets/js/settings.js`, `templates/inbox/connection.html` (power radio group)
- Tests: `laptop/test_warm.py`, `laptop/test_helper_scan.py`, `inbox/tests/test_warm_beat.py`, `inbox/tests/test_settings_a11y.py`
- Docs: ADR-0017, `docs/architecture/components/laptop-bot.md`, `docs/security/threat-model.md` (T16), `docs/testing/strategy.md`, `docs/INDEX.md`, the plan README and T06 status

## Verification (commands run + results)
- Tests added: see the files above. The docs writer ran no commands; the build and test results belong to the PR.
- Unverified against the real site: all of it; no real TikTok page was used.
- Unverified on real laptops: the Battery Status API exists only in Chromium browsers; a desktop with no battery may report charging at 100%; unreadable is treated as plugged in, except in Always save battery, which acts as on battery.
- Accepted risk: a program running as the owner can fake a "plugged in, full" heartbeat (see T16 in the threat model).

## Follow-ups
- T07 (more windows; uses `full_power`), T08 (quick reads in the window; uses `top_refresh`).
