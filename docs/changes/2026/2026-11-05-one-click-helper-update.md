# One-click helper update
- Date: 2026-11-05
- Type: change
- Related: [ADR-0012](../../decisions/ADR-0012-helper-self-update.md), [guided helper setup](2026-11-05-guided-helper-setup.md), threat T22

## Problem
Every helper version bump meant running the setup again (file or `curl` line), even with the guided setup.

## Approach (and alternatives rejected)
- Helper version 13 adds `POST /update` and `can_update` in `/status`. New module `laptop/updater.py` (shipped in the bundle): download `<site>/inbox/laptop/bundle.zip` (5 MB cap, 20 s, same-origin redirects only), accept only `pyproject.toml`, `laptop/__init__.py` and plain `laptop/<name>.py` files with a higher `HELPER_VERSION`, stage them, run the staged code once in a separate Python (import, server on a free port, version check), swap in with the old files kept in `.update-old` (restored if the swap fails), then restart the helper with the start-at-login command (Mac: in place with `exec`; Windows: a detached new process). Refused in a project checkout. The route takes nothing from the request.
- Settings: when the helper reports an older version and `can_update`, the setup box shows **Update helper now** instead of the file/`curl` steps; it waits until `/status` shows the new version and says so in the status line. Older helpers still see the manual setup.
- Rejected: silent updates (need signing, ADR-0012); automatic roll-back after the restart (the helper cannot supervise its own replacement safely; the start-up check before the swap and the kept `.update-old` copy stand in).

## Files touched
`laptop/updater.py` (new), `laptop/helper.py` (version 13, `/update`, restart), `laptop/test_updater.py` (new), `inbox/laptop_install.py` (bundle list), `templates/inbox/connection.html`, `assets/js/laptop.js`, tests in `inbox/tests/test_laptop_install.py`, docs (ADR-0012, threat model T22, laptop-bot, testing strategy, index).

## Verification (commands run + results)
- `laptop.test_updater`: 32 OK. Real start-up check in a separate Python (good code passes; unparseable code and a wrong version fail with no error detail shown), every refusal (bad names, links, missing files, too many or too large, not a zip, cross-origin redirect, project folder), swap, kept pictures, restore after a failing swap, the route (token, Origin, busy, refusal text, crash gives a plain 500, nothing newer does not restart, status flag) and both restart commands (with fake `exec`/`Popen`).
- End to end with real processes: a helper in a folder marked version 1 updated itself from a local copy of the site to the then-current version 10 (13 after merging main), restarted in place (second "Listening" in its log), kept `.update-old`, left no staging folder, and a second press said already current.
- Page in headless Chromium with a fake helper: `can_update` shows the button and hides the file steps, the status line reports "Updated to version" plus the number; an older helper shows the manual setup. Test deleted after the run.
- Not verified: the restart under launchd and the Windows Startup script on real machines, `uv run` re-resolving packages on restart, and an update that adds a package.
