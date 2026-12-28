# An update bar that stays until Nyro is current

Date: 2026-12-28

## What
The "Nyro needs an update" pop-up is now a bar on every page except Settings. It
stays until Nyro is current and links to Settings, where Update Nyro now is.
Updates are still started by hand. No helper change, so no new helper version.

## Why
Send fixes run on the laptop and do nothing until Nyro is updated. The pop-up
left after 15 seconds, showed once per tab (so not for a later version), and a tab
left open across a deploy did not know the new version.

## How
`assets/js/autoread.js` keeps the bar beside `#main`, re-checks after a tab change
and on focus, and reads the current version from `GET /inbox/profile/`.

## Tests
`inbox/tests/test_helper_update_notice.py`, in Chromium against a fake helper.
Not tried with a real Nyro on a laptop.
