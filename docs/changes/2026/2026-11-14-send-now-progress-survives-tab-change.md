# Send now keeps showing its progress across tabs
- Date: 2026-11-14
- Type: fix
- Related: [laptop bot](../../architecture/components/laptop-bot.md), [streaks](../../architecture/components/streaks.md)

## Problem
Press Send now, then open Streaks, Settings or back to the Dashboard: the page body is swapped for a fresh one with an enabled "Send now" button, although Nyro is still sending. Nothing showed that a send was going, and a second press was possible (Nyro answers 409).

## Approach
- `assets/js/send-all.js` keeps the run state in the script (which a tab change does not reload) and repaints the busy button and a new progress panel after every page swap (`htmx:afterSwap` / `afterSettle`).
- The run is also saved in `sessionStorage` (`sendRun`: helper address, counts, deadline; no token), so a full reload in the same tab picks the polling up again. It is cleared when the run ends, before the sends are recorded, so a reload cannot record them twice.
- New panel in `templates/streaks/_send_all.html` (Dashboard and Streaks): "Sent 12 of 53 chats", a percentage and a `<progress>` bar.
- Helper version 20: `GET /status` has `progress: {done, total}` while a send by chat names runs (sent + emoji + failed so far, from the live result the bot fills). `sender.send_chats` takes an optional `out` for that. With an older helper there is no `progress`: the panel says "Still working" and shows a moving bar, no percentage.
- Rejected: estimating the percentage from elapsed time (it would show a number Nyro never reported).

## Files touched
`assets/js/send-all.js`, `assets/css/app.css`, `templates/streaks/_send_all.html`, `laptop/helper.py` (version 19 to 20), `laptop/sender.py`, `laptop/test_helper_scan.py`.

## Not verified
- Not run against a real TikTok send or looked at in a real browser; see the test notes in the reply.
- The helper must be updated to version 20 (Settings, Update Nyro) for the percentage.
