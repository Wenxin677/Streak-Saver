# Light / dark switch next to the name
- Date: 2026-11-04
- Type: feat
- Related: none

## Problem
The CSS already had a dark theme that followed the device, but the owner could not choose Light or Dark.

## Approach (and alternatives rejected)
A round button beside the profile chip flips `data-theme` on `<html>` and saves the choice in `localStorage`. `assets/js/theme.js` loads in `<head>` without `defer` so the saved choice applies before first paint (no flash); it must be an external file because the CSP allows no inline scripts. With no saved choice the device decides. Rejected: a server-side setting (needs a schema change for a per-device preference).

## Files touched
`templates/base.html`, `assets/js/theme.js`, `assets/css/app.css`, `accounts/tests/test_pwa.py`, docs.

## Verification (commands run + results)
- ruff clean; `accounts` tests OK (new: script loads in head, toggle in the signed-in header).
- Headless Chromium on the running app: starts on the device theme, click switches to dark and updates the label, the choice survives a reload, clicking again returns to light.
- Not verified: phone-width layout and the installed PWA.

## Follow-ups
- None.
