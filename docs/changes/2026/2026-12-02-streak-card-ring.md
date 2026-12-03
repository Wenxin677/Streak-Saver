# Streak cards: state ring
- Date: 2026-12-02
- Type: feature
- Related: [dashboard notices](2026-11-27-dashboard-shows-new-renamed-missing-chats.md)

## Problem
- A chat card on the Streaks page showed a flame, the name and grey text ("Not sent today"). The state was easy to miss in a long list.

## Approach
- The avatar sits in a ring that carries the state: orange to send, green sent today, dashed grey when paused or waiting for a reply. A chat with no streak has no ring.
- No day count is shown on the card (the owner does not want it). The flame is gone with the chip; a chat that owes a reply has the hint "They sent something. Reply to light it up." as the ring's tooltip.
- The state is one short word under the name: To send, Sent (with a tick), Reply, Paused, No streak.
- Screen readers still get the full sentence ("Not sent today", "Sent today", "Waiting for your reply", "Paused") in a visually hidden span,. The wording tests keep passing for that reason.
- Flat surfaces only, using the existing tokens, so the dark theme follows without extra rules.

## Files touched
- `templates/inbox/inbox.html`, `assets/css/app.css`.

## Verification
- Real Chromium against a local server with seven chats covering every state, light and dark at 1280 px and phone width at 400 px: nothing clipped or overlapping. Ruff clean; the `inbox`, `streaks`, `accounts` and `core` suites run (see the commit for counts).

## Not verified
- Real TikTok profile pictures inside the ring (the demo used the letter fallback), and a very long chat name.
- The same card on the All chats picker tab, which uses its own markup and is unchanged.
