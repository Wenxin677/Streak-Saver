# Laptop bot (pyautogui)

- Status: experimental, not yet run on a real screen
- Last updated: 2026-11-04

## What it is
`laptop/streak_bot.py` runs on the owner's laptop, outside the server. It opens TikTok's Messages page in the default browser (already signed in), finds chats with a streak flame by matching a picture on the screen, and clicks the chat, the sticker button and the sticker. It does not touch the Django app or its database.

## Connect: reading the chat list (ADR-0009)
The Settings page's single **Connect** button calls the helper's `POST /scan`; `laptop/scan.py` opens a visible Chrome/Edge/Chromium window (Playwright) on TikTok's Messages page using the profile folder `<config dir>/streak-saver/tiktok-profile` (mode 700, holds the TikTok login, never leaves the laptop). The first time the owner signs in in that window (up to 5 minutes; if TikTok lands on the home page after sign-in it is sent back to Messages). The list is scrolled to the end and read with the page script in `inbox/adapters/selectors.py` (`READ_ROWS`; shipped in the bundle as `laptop/tiktok_selectors.py`). `GET /scan` returns `{running, phase (opening|login|reading|done|error), chats, problem}`; the page then posts the chats to `POST /inbox/import/` and opens the picker. `/status` has `can_scan`; `/stop` and `/quit` also end a scan; a scan and a bot run never overlap (409). Needs no pictures. Unverified against the real site.

## Auto-read when the site opens
`assets/js/autoread.js` (loaded on every signed-in page) asks the helper to scan when all hold: the account was linked before, this browser has the helper token (saved by Connect), the Settings switch (`localStorage` `autoReadChats`) is not off, the last auto-read (`autoReadAt`) is over 30 minutes old, and the page is not Settings. It calls `GET /status` (needs `can_scan`, nothing running), `POST /scan`, polls `GET /scan`, then posts the chats to `/inbox/import/` (the same call as Connect) and shows a toast; on the dashboard and Streaks it re-fetches `#main`. If the scan reaches the `login` phase it calls `POST /stop` and tells the owner to press Connect. It never starts the pairing Allow prompt. A web page cannot read the owner's own browser session, so the helper's Chrome/Edge window with its own saved login does the reading.

## Sending from the Connect window (current way)
The page's Run on my laptop and Test run send `POST /run {"dry_run": bool, "handles": [...], "emoji": bool}` (`emoji` is optional, needs `handles`, and makes the run type only the flame emoji, no sticker; the Streaks page's per-chat Send now uses it, and Settings' Run on my laptop sends it while the What to send setting is Emoji, the default) (handles: at most 200 strings of 1 to 200 characters, repeats dropped; body cap 32 KB). `laptop/sender.py` opens the same persistent-profile window, finds each chat by @name, name or profile link, sends the first sticker and confirms it by counting message elements; an unconfirmed sticker falls back to a flame emoji. `/result` then has `sent_handles`, `emoji_handles`, `failed_handles` and the page posts them to `POST /inbox/sends/`. No pictures, no mouse control, no pyautogui. A `/run` body without `handles` still runs the picture bot below, which the page no longer uses. Unverified against the real site.

## Why
The server's headless browser was refused by TikTok (datacenter address, headless browser) and was removed ([ADR-0010](../../decisions/ADR-0010-remove-server-side-tiktok.md)). A real browser on the owner's own screen, where the owner signs in, avoids that. Trade-off: it is slower and more fragile than Playwright, and takes over the mouse while it runs.

## Setup
1. Install the optional `laptop` group (pyautogui, opencv-python, Pillow; approved by the owner): `uv sync --group laptop`. Plain `uv sync`, the Dockerfile and CI do not install it.
2. Cut three small screenshots from your own screen into `laptop/images/`: `streak.png` (the flame beside a chat name), `sticker_button.png`, `sticker.png`. Cut them at the same browser zoom and screen scaling you run with.
3. Sign in to tiktok.com in your default browser.
4. `uv run --group laptop python laptop/streak_bot.py --dry-run` first (sends nothing), then without the flag.

## One-time install and the Connect button (ADR-0006, ADR-0007)
On the Settings page, press "Set up my Mac" or "Set up my Windows PC" (ADR-0007): the site gives a small installer that downloads the helper into `~/StreakSaverLaptop` (Mac) or `%LOCALAPPDATA%\StreakSaverLaptop` (Windows) and runs the install below, with the site address already filled in. Mac fallback: `curl -fsSL <site>/inbox/laptop/install.sh | bash`. Re-running updates the helper and keeps the pictures. `uv` must already be installed. From a copy of the project, double-click `laptop/install.command` (Mac) or `laptop/install.bat` (Windows) once. It runs `uv run --group laptop python laptop/helper.py install`: saves the site address (asks once), creates the token, quits an older helper, writes the start-at-login entry (Mac `~/Library/LaunchAgents/com.streaksaver.helper.plist`, restart only after a crash; Windows `...\Startup\StreakSaverHelper.vbs`, no window) and starts it, runs the picture wizard if pictures are missing, then opens the Settings page. There the Connect button fetches the token from `GET /pair` (open for 10 minutes, once; after that the laptop shows an Allow / Don't allow prompt, ADR-0008) and checks the helper. `helper.py pair` reopens the window; `helper.py uninstall` removes the entry. Other systems get a message to use `start-helper`. The service's output goes to `<config dir>/streak-saver/helper.log` on a Mac.

"Stop the bot" on the page is always enabled and ends a run after its current step. "Close helper" (under Advanced) quits the helper until the next login or installer run.

## Local helper (button on the Settings page)
`laptop/helper.py` is a small standard-library HTTP server for the owner's laptop (ADR-0005). The Settings page's "Run on my laptop" and "Test run (sends nothing)" buttons call it with `fetch`; the Render site itself never controls the mouse.

- Start it by hand (the installer normally does this at login): `uv run --group laptop python laptop/helper.py --site https://<the site>` (the Settings page keeps the command in its error messages). It listens on `127.0.0.1:18765` only (`--port`, with `LAPTOP_HELPER_PORT` set on the site to match, because the CSP `connect-src` follows it).
- The first start writes a random token to `<config dir>/streak-saver/helper-token` (mode 600; `~/.config`, `$XDG_CONFIG_HOME`, or `%APPDATA%`). The page gets it from `/pair` (see above) and keeps it in that browser's `localStorage` (Forget removes it; Advanced still allows pasting it).
- Every request needs the token (`Authorization: Bearer`), `Origin` equal to `--site`, and a loopback `Host`; otherwise an empty 403. Preflight is answered for that origin only, with `Access-Control-Allow-Private-Network: true`.
- Endpoints: `GET /pair` (no bearer token; only inside the pairing window), `GET /status` (ready, running, which of the three pictures exist, last result), `POST /run` with `{"dry_run": true|false}` (202; 409 when a run is going; 422 when pictures or packages are missing; 413 over 1 KB), `GET /result`.
- It reuses `streak_bot.Bot`, `RealScreen` and `missing_images`. The request logic (`HelperCore`) is separate from the sockets.
- Start it with one double-click: `laptop/start-helper.command` (Mac) or `laptop/start-helper.bat` (Windows). The first start asks for the site address and saves it in `<config dir>/streak-saver/helper-site`; later starts need no arguments. Default port only; for another port use the terminal command.
- Stop and Quit: `POST /stop` sets a flag the bot checks before opening the page, at the top of each loop, before each chat click and before the sticker click, so a stop ends the run after the current step, closes only a tab the bot opened, and reports "Stopped from the Settings page.". `POST /quit` does the same, then shuts the helper down after the answer is sent (waits up to 20 s for the tab to close). Both need the same token, origin and host as every other request. The screen-corner fail-safe still works and is instant.
- Page states: helper not running (shows the start command), wrong token, missing pictures (shows the capture command), running, done (sent, skipped), error.

### Guided capture
`uv run --group laptop python laptop/helper.py capture` walks through the three pictures. For each: hover the TOP-LEFT corner of the thing and press Enter, then the BOTTOM-RIGHT corner and press Enter; after a short countdown (so the browser is in front) it cuts the screenshot, scaled by the same screenshot-to-screen ratio `RealScreen` uses, and shows the size. Enter keeps it, `r` redoes it, `s` skips. Sizes under 8 px or over 400 px per side are refused. An existing picture is replaced only when the new one is kept.

## Safety
Push the mouse into a screen corner to stop it (pyautogui fail-safe), also when started from the page. Once a day at most (ADR-0001). The pictures in `laptop/images/` may show contact names: do not commit them.

## Tests
`DEBUG=1 uv run python manage.py test laptop` drives the bot with a fake screen and the helper with a fake bot (auth, origin, host, preflight, busy, body cap, token file, capture maths and wizard) and loopback sockets. The real screen, matching confidence and waits are unverified. Also unverified: `install` on a real Mac and Windows (the launchd and Startup-script files are tested as text with a fake `launchctl`/`wscript`), the macOS permission prompts for a login-started helper, the capture wizard on a real display, and how real browsers treat an https page calling `http://127.0.0.1` (Private Network Access, mixed content; Safari may block it). The page script was driven once in headless Chromium against a fake bot, same-origin on loopback, which does not exercise Private Network Access.
