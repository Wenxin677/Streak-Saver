# ADR-0006: One-time installer, start at login, and pairing by the Connect button
- Status: accepted
- Date: 2026-11-04

## Context
ADR-0005 left four manual steps: pull and sync, double-click a launcher and keep its window open, paste a token, and cut the pictures in a terminal. The owner wants the Settings page's Connect button to do everything. A web page cannot start programs, so something must already be running on the laptop; the goal is to make that a single one-time double-click.

## Decision
- `helper.py install` (run by `laptop/install.command` / `install.bat`): saves the site address, creates the token, asks any running helper to quit, writes a start-at-login entry (Mac LaunchAgent that restarts only after a crash, not after Quit; Windows Startup-folder script with no window) and starts the helper now, runs the picture wizard when pictures are missing, then arms pairing and opens the Settings page. `uninstall` removes the entry and stops the helper; `pair` re-arms pairing and reopens the page.
- Pairing: `GET /pair` returns the token without a bearer token, but only for the exact `--site` Origin and a loopback Host, only once, and only within 10 minutes of `install`/`pair` (a mode-600 `helper-pair` file holds the time; whoever deletes it wins). The page stores the token in `localStorage` as before. The token never appears in a URL or the terminal.
- The Connect button pairs if needed and checks the helper. Stop the bot is always enabled; Close helper moved under Advanced.

## Alternatives considered
- Token in the URL fragment (`#pair=...`): no new route, but the token lands in browser history and is lost when the login page redirects. Rejected.
- `/pair` open whenever no browser is paired: a race any local user could win at any time. Rejected for the 10-minute, one-shot window the owner opens.
- A custom URL scheme to launch the helper from the Connect button: no result back to the page, and any page can trigger it (see ADR-0005). Rejected.
- Installing `uv` or pulling code from the installer: runs downloaded code unasked. Rejected; the installer says what is missing.

## Consequences
- Good: one double-click per laptop, then only the Connect button.
- Bad: still one manual step the web cannot remove (the installer), and `uv` must already be installed.
- Bad: a helper started by the OS is not in a Terminal; on macOS the Accessibility and Screen Recording permissions apply to the `python` it runs, and the first request for them has not been seen on a real Mac.
- Bad: a local user on the same machine who reaches `127.0.0.1` inside the 10-minute window, with a forged Origin, could take the token. A user who can do that can already read the owner's files only if they are the same user; a different user cannot, so the window is short and one-shot. Accepted (T17).
