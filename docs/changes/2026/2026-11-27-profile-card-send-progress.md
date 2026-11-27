# Profile card: Send now shows its progress
- Date: 2026-11-27
- Type: feature
- Related: [profile card switcher](2026-11-27-profile-card-account-switcher.md), [Send now progress](2026-11-14-send-now-progress-survives-tab-change.md)

## Problem
- Send now in the profile card only changed its button to "Sending…". The page's own Send now shows a progress panel ("Sent 2 of 5 chats", a percentage and a bar); the card showed none.

## Approach
- The card's run row carries the same progress panel markup (`data-send-progress`) as `templates/streaks/_send_all.html`. `assets/js/send-all.js` already redraws every such panel on the page, so no script changed. The card shows the panel while a run is going, including when the card is opened in the middle of one.
- A long account name no longer pushes a row past the card's edge: the switch button reads **Use** and keeps the account name for screen readers (visually hidden), so the **In use** marker and the button always fit.

## Files touched
- `templates/inbox/_profile.html`.
- Test: `inbox/tests/test_views.py` (`ProfileCardTests`).

## Verification
- Ruff check and format: clean.
- `inbox.tests.test_views`, `test_accounts`, `test_page_transitions`, `accounts`, `streaks.tests.test_views` and `test_send_resume`: 128 tests, OK. The full suite was not re-run.
- Real Chromium against a local server and a stand-in Nyro: the panel is hidden before a send, then shows "Sent 2 of 3 chats 67%" with the bar at 67 while the button reads "Sending…"; no console errors; the long-name row fits.

## Not verified
- A real Nyro and a real send. The stand-in only answers `/status` and `/run`.
- Phone width and dark mode.
- Switching accounts is still blocked only when Nyro reports it busy at the moment the card opens, not live during a send started from the card.
