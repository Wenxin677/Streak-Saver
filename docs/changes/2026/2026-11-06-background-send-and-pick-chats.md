# Background window, close when done, and send to chosen chats
- Date: 2026-11-06
- Type: change
- Related: [laptop bot](../../architecture/components/laptop-bot.md), [ADR-0010](../../decisions/ADR-0010-remove-server-side-tiktok.md)

## Problem
1. Send now left a TikTok window on screen and the owner had to watch it.
2. Send now always went to every streak chat; there was no way to send to just one.

## Approach (and alternatives rejected)
- The window already closed when the send loop ended (`send_chats` closes the context in `finally`); a test now pins that: the window closes as soon as every chat is done, on Stop, on a crash and when the run ends early.
- **Background window** (helper version 14): `scan.launch(..., background=True)` opens the same real, non-headless Chrome/Edge window far off the screen (`--window-position=-32000,-32000`) with the flags that stop Chrome slowing a page it thinks is hidden. Send now always uses it. The automatic read when the site opens uses it too (`POST /scan {"background": true}`); Connect stays visible because the owner may have to sign in.
- A background window cannot be signed in to, so if TikTok shows no chats and the login cookie is missing the run ends at once with "TikTok wants you to sign in again. Press Connect on the Settings page..." and the window closes. Slow loading with a valid login is still waited for.
- Rejected: true headless mode. TikTok refused the headless browser (ADR-0010). An off-screen real window is less likely to be refused; this is unverified (see below).
- **Choose chats**: on the Streaks tab each chat that Send now would send to has a tick box. Ticked chats narrow the send to those; none ticked sends to all, as before. The button reads "Send to N selected". Browser-side only (`assets/js/send-all.js`); the helper and the server are unchanged, and the server still logs only the account's own chats.

## Files touched
`laptop/scan.py`, `laptop/sender.py`, `laptop/helper.py` (version 14, `background` flag), `assets/js/autoread.js`, `assets/js/send-all.js`, `assets/css/app.css`, `templates/inbox/inbox.html`, tests in `laptop/test_sender.py`, `laptop/test_helper_scan.py`, `inbox/tests/test_views.py`, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test laptop.test_sender laptop.test_helper_scan laptop.test_scan laptop.test_helper inbox.tests.test_views streaks`: 223 tests OK. New tests: window closes after a send, background launch flags and non-headless, signed-out background run ends with the sign-in message and closes, slow-but-signed-in is waited for, a visible window still waits for sign-in, `/scan` `background` flag (accepted, default off, bad values 400), tick boxes only on chats Send now would send to.
- `ruff check` and `ruff format --check` on `laptop` and `inbox/tests`: clean.

## Not verified
- That TikTok accepts an off-screen window the way it accepts a visible one, and that Chrome keeps it at full speed on every OS (Windows and Mac window managers may pull an off-screen window back onto a screen). Needs a real account.
- The tick boxes in a real browser (the template output is tested, the script is not).
- An older helper ignores the `background` flag and shows its window as before; send is always visible until the owner presses Update Nyro.
