# Installer, start at login, and a Connect button that pairs itself
- Date: 2026-11-04
- Type: feat
- Related: ADR-0006, ADR-0005, docs/architecture/components/laptop-bot.md, docs/security/threat-model.md (T17)

## Problem
Using the laptop bot from the Settings page took `git pull`, `uv sync`, starting a launcher and leaving its window open, pasting a token, and a terminal wizard for the pictures. The owner wanted the Connect button to do everything, plus a stop button.

## Approach (and alternatives rejected)
- `helper.py` gains `install`, `uninstall` and `pair`; `laptop/install.command` and `install.bat` call `install` (it syncs the packages through `uv run --group laptop`).
- Start at login: Mac LaunchAgent (restart after a crash only), Windows Startup-folder script (hidden). Re-running the installer quits an older helper first, so an update takes effect.
- `GET /pair` hands the token to the page once inside a 10-minute window the installer opens. No token in a URL, no paste.
- Settings page: Connect, Run, Test run, "Stop the bot" (always enabled), token field and Close helper under Advanced; the page shows the site address to type into the installer. On load it connects by itself.
- A port already in use now exits 0 with "already running" so the login service does not loop.
- Rejected: token in URL fragment, an always-open `/pair`, a URL-scheme launcher, auto-installing `uv` (ADR-0006).

## Plan simulations
Fresh laptop (install, picture wizard, page opens, Connect pairs); installer re-run (old helper quits, new starts, new window); window expired or used (page says to run the installer again); helper not running (page says to run the installer); token file replaced (403 clears the saved token, page says to pair again); forged `/pair` from another origin, host or method (403/405, no claim); Linux (clear refusal); Quit then reboot (helper returns at login).

## Files touched
`laptop/helper.py`, `laptop/install.command`, `laptop/install.bat`, `laptop/test_helper.py`, `assets/js/laptop.js`, `assets/css/app.css`, `templates/inbox/connection.html`, `inbox/views.py`, `inbox/tests/test_manual_streaks.py`, docs.

## Verification (commands run + results)
- `ruff format` / `ruff check`: clean. `node --check assets/js/laptop.js`: ok.
- Full suite: 321 tests OK (new: pairing window and `/pair`, plist and Windows script contents with a fake `launchctl`/`wscript`, reinstall quit over a real socket, Settings card).
- Smoke test on Linux, real helper process on loopback: `/pair` 403 before the window, token once after arming, 403 on the second try and for a wrong Origin, `/quit` 202.
- Not verified: `install` on a real Mac or Windows laptop, the macOS permission prompts for a login-started helper, the page in a browser (Private Network Access), the picture wizard on a real display.

## Follow-ups
- Run the installer on a real Mac and Windows laptop; check the macOS permission prompts for the login-started helper.
- Capturing the pictures from the page instead of the installer's terminal.
