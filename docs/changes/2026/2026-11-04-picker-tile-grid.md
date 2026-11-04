# Streak picker: a grid of tiles
- Date: 2026-11-04
- Type: change
- Related: [roomier rows](2026-11-04-picker-roomier-layout.md)

## Problem
The picker was one long list of rows with four controls each, a "days (optional)" box always showing, and Save only at the very end of the page.

## Approach (and alternatives rejected)
Each chat is a tile. Tapping the tile turns its streak on or off (a visually hidden checkbox, so the form fields are the same as before: `streak-`, `days-`, `group-`, `waiting-`, `picker`; no backend change). A lit tile shows the days box and the Group / Waiting on me chips; an unlit tile shows Remove. A search box and an All / Lit switch narrow the list, and a Save bar stays at the bottom with the number of lit chats (`assets/js/picker.js`; the page still works without it). Rejected: long-press for the extra options (not discoverable); a two-section list (more layout for the same job).

## Files touched
`templates/inbox/edit.html`, `assets/css/app.css`, `assets/js/picker.js` (new), `assets/js/remove-chat.js` (also finds `.pick-tile`), docs.

## Verification (commands run + results)
- ruff clean; `inbox` and `streaks` tests: 181 OK.
- Page rendered in headless Chromium at 1100 px and 390 px wide in dark mode; tap, search and the lit count checked.
- Not verified: the light theme, a very long list (hundreds of chats), real profile pictures, and keyboard use beyond the focus ring.

## Follow-ups
- None.
