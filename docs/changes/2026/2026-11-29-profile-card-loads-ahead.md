# Profile card loads before the click
- Date: 2026-11-29
- Type: fix
- Related: [profile card](2026-11-27-profile-card-account-switcher.md)

## Problem
- The card's body was fetched only after the click, so the card opened on "Loading…" while the server built it, and Nyro was asked only after that.

## Approach
- The profile chip no longer fetches on `click`; it listens for a custom `profile:load` event (`hx-trigger="profile:load"` in `templates/base.html`).
- `assets/js/profile-card.js` sends that event 600 ms after the page loads and again on pointer-enter, focus, touch and click on the chip. A card loaded less than 20 s ago is reused; an older one is shown at once and refreshed behind it. The Nyro check runs when the body settles, so it is usually done before the click.
- A timer is used, not `requestIdleCallback`: the animated pet keeps the page busy and the callback never ran in a test browser.

## Files touched
- `templates/base.html`, `assets/js/profile-card.js`, `inbox/tests/test_page_transitions.py` (new test: the card is filled in before the click and not "Loading" when it opens).

## Verification
- `inbox.tests.test_page_transitions`, `inbox.tests.test_views`, `inbox.tests.test_accounts`: 53 tests OK (real Chromium). Ruff check and format: clean.

## Not verified
- Timing against the deployed site, a real Nyro helper, and a phone-width screen.
- A refresh up to 20 s old can show "Last checked" slightly behind; the next open refreshes it.
