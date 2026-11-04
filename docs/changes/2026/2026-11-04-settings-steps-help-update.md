# Settings: steps, Help, and a Check / Update helper button
- Date: 2026-11-04
- Type: feat
- Related: [2026-11-04-settings-redesign-trim-dashboard.md](2026-11-04-settings-redesign-trim-dashboard.md)

## Problem
Settings mixed one-time setup, daily actions and rarely used controls, so the owner felt lost. An old helper on the laptop answered Send now with "Pictures are missing." and left profile pictures blank, with no way to tell it was out of date.

## Approach (and alternatives rejected)
Four sections: Start here (1 Laptop helper, 2 Connect, 3 Pick streaks, 4 Send now), What to send, Help (click-to-open answers, each with a fix button), Advanced (Run, Test run, Stop, token, Close helper). The helper now has `HELPER_VERSION`, reported on `/status`; the site reads the same number from the bundled file, so **Check helper** says up to date or out of date and shows only the update button for this computer's system. The same checks run on load when this browser already has the token. A "Pictures are missing" answer from an old helper (Settings Run, Send now) now says to update. Rejected: a separate version constant in settings (could drift from the file); an in-place self-update endpoint on the helper (new remote-code path on a localhost service, not needed: re-running the installer already updates).

## Files touched
`templates/inbox/connection.html`, `assets/js/laptop.js`, `assets/js/settings.js`, `assets/js/send-all.js`, `assets/css/settings.css`, `inbox/laptop_install.py`, `inbox/views.py`, `laptop/helper.py`, tests, docs.

## Verification (commands run + results)
- `ruff check` clean; full test suite OK (new: `/status` version, site version on the page, four sections and Check button, Pictures-missing answer in Help).
- Headless Chromium against the running site with a stub helper: version 2 shows "Out of date" with the update box and only the Windows button for a Windows browser; version 3 shows "Running, up to date" with the box hidden; Help button jumps to Start here and runs the check; no console errors.
- Not verified: a real helper on a real laptop, the Mac button choice on a real Mac, phone-width layout, the installer actually replacing an old helper.

## Follow-ups
- Bump `HELPER_VERSION` in any later change that needs a newer helper.
