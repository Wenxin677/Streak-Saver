# Profile card: switch TikTok accounts and more
- Date: 2026-11-27
- Type: feature
- Related: [multiple accounts](2026-11-04-multiple-tiktok-accounts.md), [inbox](../../architecture/components/inbox.md)

## Problem
- Switching between linked TikTok accounts meant leaving the page for Settings. The profile card only showed numbers and a stale note ("The TikTok handle is not read yet, so the app username is shown.").

## Approach
- The card keeps the app username in its header and lists the owner's TikTok accounts (up to 5). The one in use is marked **In use**; every other row has a **Use** button.
- A switch from the card is an htmx POST to the existing `inbox:account_switch`. With the `HX-Request` header the view answers `204` with `HX-Refresh: true`, so the whole page reloads and every page script (`autoread.js`, `send-all.js`, `laptop.js`) picks up the new account; the card then reopens by itself (a `sessionStorage` flag set before the request, cleared once used or when a switch fails). Without htmx the view still redirects to Settings as before.
- The card also has: **Read chats** and **Send now** for the account in use (the card carries its own chat list, `#profile-send-handles`, named by `data-handles` on its button), **Add account** (a plain POST to the existing `inbox:account_add`, which lands on Settings where Connect is), a Nyro status line (running and up to date, needs an update, not running, not trusted, or not connected), Theme and Log out copies, and the TikTok settings link. The top bar keeps its own theme and Log out buttons.
- Account buttons are held while Nyro reports it is running or scanning, so a switch does not interrupt a read or send.
- Settings now says **In use** (was "Active") so both places use the same word.
- The stale handle note is gone.

## Files touched
- `inbox/views.py`: `profile` adds the account list and send data; `account_switch` answers htmx requests.
- `templates/inbox/_profile.html`, `templates/base.html`, `templates/inbox/connection.html`, `assets/css/app.css`.
- `assets/js/profile-card.js` (new); `assets/js/send-all.js` (`handles(button)` reads the list the button names, default unchanged).
- Tests: `inbox/tests/test_views.py`, `inbox/tests/test_accounts.py` (one expected label changed from "(Active)" to "(In use)").

## Decisions
- A switch reloads the page. Swapping only the card would leave the page scripts reading and sending for the old account.
- No server session or token is shown in the card; the helper token is read from `localStorage` and sent only to the helper on `127.0.0.1`.

## Verification
- Ruff check and format: clean.
- Full suite before the last review fixes: 684 of 685 passed; the one error was a browser test (`test_a_failed_preload_falls_back_to_the_normal_tab_request`) that timed out under heavy load and passed when run alone. After the fixes: `inbox.tests.test_accounts`, `inbox.tests.test_views`, `inbox.tests.test_page_transitions`, `accounts` and `streaks.tests.test_views`, 116 tests, all OK. The full suite was not re-run after the fixes.
- Real Chromium against a local server with two accounts: the card lists both, a switch changes the account, the page reloads and the card reopens with In use on the new account; no console errors.
- Reviewed by a code reviewer and a security reviewer; no major or security findings, minor findings fixed.

## Not verified
- The Nyro status against a real helper (only the "not connected to this browser" state was seen), the card on a phone-width screen, and dark mode.
- `profile-card.js` has no automated browser test.
- Known gaps: the card's Send now shows only a "Sending…" state (no progress panel); on the Streaks page, chats ticked there also narrow the card's Send now; a very long account name is clipped on its Use button.
- A switch while a read is in flight is blocked only when Nyro reports it busy.
