# Streak picker: roomier rows and a chat count
- Date: 2026-11-04
- Type: fix
- Related: [all chats, remove, new alert](2026-11-04-all-chats-remove-new-alert.md)

## Problem
Each picker row put the name, four controls and the Remove button on one line, so names were squeezed to a letter or two and the page felt crowded.

## Approach (and alternatives rejected)
Each row is now two lines: avatar, name, last message and Remove on top, the controls (Streak, days, Group, waiting) below, with more padding and gaps. The days box is wider so its hint is not cut off. The page also says how many chats were read and when, with a pointer to Connect, so a short list is noticed. Rejected: hiding the extra controls behind a menu (more clicks for the owner's main task).

## Files touched
`templates/inbox/edit.html`, `assets/css/app.css`, docs.

## Verification (commands run + results)
- ruff clean; `inbox` view, import and remove tests: 45 OK.
- Page rendered in headless Chromium at 1280 px and 420 px wide and looked at.
- Not verified: the owner's real chat list, or why a scan returned fewer chats than expected.

## Follow-ups
- If Connect still reads too few chats, the count line shows the number; send it so the scroll logic can be tuned against the real page.
