# Confirm remove button next to Undo
- Date: 2026-11-13
- Type: feature
- Related: [inbox](../../architecture/components/inbox.md)

## Problem
After pressing Remove on a chat with no streak, the removal only happened once the 5 second Undo countdown ran out. There was no way to finish it at once.

## Approach
- The Undo bar/tile now has a Confirm remove button beside Undo. It stops the countdown and sends the removal immediately, the same request the timer sends.
- Undo is unchanged. Both buttons are disabled while the removal is sent; on an error only Dismiss is shown.
- Rejected: a confirm step before the Undo bar (more clicks for the common case).

## Files touched
`assets/js/remove-chat.js`, `assets/css/app.css`.

## Not verified
- Not looked at in a browser: the two buttons side by side in the tile and in the list bar.
