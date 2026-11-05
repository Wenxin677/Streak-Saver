# A notice on every page when the laptop helper needs an update
- Date: 2026-11-05
- Type: change
- Related: [settings steps, help, update](2026-11-04-settings-steps-help-update.md), [auto-read](../../architecture/components/laptop-bot.md)

## Problem
"The helper is out of date" showed only on Settings, after pressing Check helper, or after a send had already failed. Nobody learned about a new helper version (such as the faster Send now) until something broke.

## Approach (and alternatives rejected)
- `assets/js/autoread.js` already asks the helper for `GET /status` on every page except Settings. It now compares the helper's `version` (none counts as 0) with the version the site hands out (`data-version` on `#autoread`, from the new `helper_version` context value). When older, a red toast says "The helper on your laptop needs an update. Open Settings, press Check helper, then Update." with an Open Settings link, for 15 seconds.
- Shown once per browser tab (`sessionStorage` `helperUpdateNoticed`), so it is not repeated on every page change; a new visit shows it again until the helper is updated.
- The status call used to happen only when the 30 minute auto-read was due, so the check is now made on each full page load (one local request with a 4 second limit; a helper that is not running stays quiet). The auto-read itself still follows the 30 minute clock and the Settings switch.
- No notice without the saved helper token, for a TikTok account not linked yet, or on Settings (its own Check helper). Rejected: a banner stored on the server, which cannot know the version of a helper on the owner's laptop.

## Files touched
`assets/js/autoread.js`, `assets/css/app.css` (`.toast-link`), `templates/base.html`, `accounts/context_processors.py`, `inbox/tests/test_helper_update_notice.py`, docs.

## Verification (commands run + results)
- `inbox.tests.test_helper_update_notice`: 8 OK in Chromium against a fake helper (older, no version, current, newer, not running, no token, Settings page, once per tab, version on the page). The three tests about the notice itself fail on the old script. ruff check and format clean.
- Not verified: the notice against a real laptop helper from the live site (Private Network Access in real browsers is still unconfirmed, see the laptop bot page).
