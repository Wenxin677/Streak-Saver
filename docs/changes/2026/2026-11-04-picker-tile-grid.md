# Streak picker: a grid of tiles
- Date: 2026-11-04
- Type: change
- Related: [roomier rows](2026-11-04-picker-roomier-layout.md)

## Problem
The picker was one long list of rows with four controls each, a "days (optional)" box always showing, and Save only at the very end of the page.

## Approach (and alternatives rejected)
Each chat is a tile. Tapping the tile turns its streak on or off (a visually hidden checkbox, so the form fields are the same as before: `streak-`, `days-`, `group-`, `waiting-`, `picker`; no backend change). A lit tile shows the days box and the Group / Waiting on me chips; an unlit tile shows Remove. A search box and an All / Lit switch narrow the list, and a Save bar stays at the bottom with the number of lit chats (`assets/js/picker.js`; the page still works without it). Rejected: long-press for the extra options (not discoverable); a two-section list (more layout for the same job).

## Files touched
`templates/inbox/edit.html`, `assets/css/app.css`, `assets/js/picker.js` (new), `assets/js/remove-chat.js` (also finds `.pick-tile`), `config/settings.py` (field limit), `inbox/tests/test_manual_streaks.py`, docs.

## Verification (commands run + results)
- ruff clean; `inbox` and `streaks` tests: 181 OK.
- Page rendered in headless Chromium at 1100 px and 390 px wide in dark mode; tap, search and the lit count checked.
- Checked afterwards with 400 and 1100 seeded chats in headless Chromium: light theme (text contrast fine, tiles readable); page loads in about 1 s; search narrows 400 tiles in about 35 ms; the Save bar stays on screen at the bottom; profile pictures load lazily and a picture that fails to load falls back to the letter; keyboard: Tab goes search, All, Lit, then each tile (and Remove on unlit tiles), Space toggles a tile, Enter in search does not submit, the focus ring shows on the tile and chips.
- Found and fixed: Save failed (HTTP 400) above 1000 form fields, which a list of about 500 or more chats reaches (the old page had the same limit). `DATA_UPLOAD_MAX_NUMBER_FIELDS` is now 5000, with a test that fails without it.
- Not verified: real TikTok picture URLs (the test pictures were local), a screen reader, a phone with the real keyboard. With hundreds of chats a keyboard user has to Tab a long way; the search box is the shortcut.

## Follow-ups
- None.
