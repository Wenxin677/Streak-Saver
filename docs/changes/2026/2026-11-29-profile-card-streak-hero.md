# Profile card: streak hero layout
- Date: 2026-11-29
- Type: feature
- Related: [profile card](2026-11-27-profile-card-account-switcher.md), [loads ahead](2026-11-29-profile-card-loads-ahead.md)

## Problem
- "23 hours, 2 minutes ago" wrapped onto two lines, the two-column stats sat unevenly, the Nyro line was long and the footer buttons were cramped.

## Approach
- The card leads with the number that matters: a flame and the count of live streaks, "across N chats", when chats were last read, and the Nyro status line, all in one tinted block.
- **Send now** (primary) and **Read chats** sit full width under it.
- Accounts are chips: the one in use is outlined (screen readers hear "(In use)"), the others switch on one tap, and Add is a chip. Switching still reloads the page and reopens the card.
- Footer: TikTok settings on the left, theme and Log out on the right, as quiet buttons. The header avatar is smaller.
- All script hooks (`data-card-*`, `data-send-all`, `data-read-now`) are unchanged. The run buttons carry no icons because `send-all.js` replaces their text while sending.

## Files touched
- `templates/inbox/_profile.html`, `templates/base.html`, `assets/css/app.css`; `inbox/tests/test_views.py` (the stats assertions follow the new markup).

## Verification
- Real Chromium against a local server with two accounts, dark and light, 1280 px and 390 px wide: card renders, nothing clipped. Ruff clean; `inbox`, `accounts` and `streaks` suites run (one test asserted the old markup and was updated); the three affected suites re-run, 53 OK.

## Not verified
- A real Nyro helper (only "not connected to this browser" was seen), an account switch after this change in a browser, and a very long account name.
- The footer wraps to two rows at phone width.
