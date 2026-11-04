# One Send now button that sends from the laptop
- Date: 2026-11-04
- Type: fix
- Related: ADR-0003, ADR-0009

## Problem
On the hosted site, Send now showed "TikTok signed you out. Connect your account again." every time. That button used the saved TikTok session in the server's headless browser, which TikTok keeps refusing from a datacenter address (ADR-0001's known risk), and the cookie form that could renew it was removed from Settings. The dashboard also had two Send now buttons (hero and a card at the bottom), and the Streaks page one per chat.

## Approach (and alternatives rejected)
- One **Send now** button, on the dashboard hero and on the Streaks page. A press asks the laptop helper (the paired token in this browser) to send the message to every streak chat not sent to today, with no confirmation. The default message is the fire emoji (`emoji: true` while the setting is Emoji). When it ends the page posts the result to `/inbox/sends/`, swaps `#main` so the figures update, and shows a toast ("Sent 🔥 to N chats", or what went wrong). `assets/js/send-all.js` replaces `assets/js/chat-send.js`; `streaks.services.send_all_context` supplies the handles and the message kind.
- The bottom Send now card and the sign-out banner on the dashboard and Streaks page are gone. The per-chat buttons are gone.
- The server-side Send now (`send_now`, `send_status`, `runs.py`) is left in place but no page links to it. Rejected: renewing the server session (cookie paste returns, and TikTok still signs a datacenter browser out) and deleting that code without the owner's say-so.
- If the helper is not running or not paired, the toast says to open Settings and press Connect.

## Files touched
`templates/streaks/_send_all.html`, `templates/streaks/dashboard.html`, `templates/inbox/inbox.html`, `templates/base.html`, `assets/js/send-all.js`, `assets/js/chat-send.js` (deleted), `assets/js/app.js`, `assets/css/app.css`, `streaks/services.py`, `streaks/views.py`, `inbox/views.py`, tests, docs.

## Verification (commands run + results)
- ruff clean; `streaks.tests.test_views`, `streaks.tests.test_send_now`, `inbox.tests.test_views` pass (40 tests).
- Headless Chromium with a fake helper: one button on the dashboard and on Streaks, none per chat, no bottom card; one press sent `{"dry_run":false,"handles":["@leo","@mia"],"emoji":true}`, polled, posted the sends, refreshed the figures (replied 0 to 2) and toasted "Sent 🔥 to 2 chats."; no confirm dialog.
- Not verified: sending against the real TikTok, so whether the helper's own TikTok window stays signed in is untested.

## Follow-ups
- Remove the unused server-side Send now code (`runs.py`, `SendRun` views) once the owner agrees.
