# Read chats opens in the background
- Date: 2026-11-06
- Type: change
- Related: [laptop bot](../../architecture/components/laptop-bot.md), [ADR-0009](../../decisions/ADR-0009-connect-reads-chats-in-laptop-browser.md), [background send](2026-11-06-background-send-and-pick-chats.md)

## Problem
The Settings page's Read chats button opened a visible TikTok window on the laptop every time, even when the owner was already signed in and nothing needed their attention.

## Approach (and alternatives rejected)
- The button now asks for `POST /scan {"background": true, "reopen_to_sign_in": true}` (helper version 17). The window opens off the screen as Send now does.
- If TikTok shows the login page (no login cookie), `scan.scan` closes the off-screen window and opens a visible one, so the owner can sign in as before. Slow loading with a valid login is still waited for, in the background.
- The automatic read on site open is unchanged: background only, never a visible window (`reopen_to_sign_in` is off there).
- Rejected: always visible (the problem), and true headless (TikTok refused it, ADR-0010).
- Status text no longer says "Leave the window open" for a quiet read.

## Files touched
`laptop/scan.py`, `laptop/helper.py` (version 17, `reopen_to_sign_in` flag), `assets/js/laptop.js`, tests in `laptop/test_scan.py`, `laptop/test_helper_scan.py`, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test laptop.test_scan.ReopenToSignInTests laptop.test_helper_scan laptop.test_helper laptop.test_sender laptop.test_updater`: 187 tests OK. `... test inbox`: 156 tests OK.
- `ruff check` and `ruff format --check` on `laptop`: clean.
- New tests: signed-out background window is closed and a visible one opened; signed-in stays in the background; without the flag no visible window opens; the flag is accepted and bad values are 400.

## Not verified
- On a real laptop with a real TikTok account: that the off-screen window is not pulled onto a screen by Windows or macOS, and that TikTok accepts it. Same caveat as Send now.
- The updated page text and the sign-in fallback in a real browser (the script was not run).
- An older helper (before 17) ignores `reopen_to_sign_in`: on a signed-out account its off-screen window cannot be signed in to. The page's update notice appears because the version went up; press Update Nyro first.
