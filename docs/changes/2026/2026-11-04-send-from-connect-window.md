# Run on my laptop sends from the Connect window, no pictures
- Date: 2026-11-04
- Type: fix
- Related: ADR-0009, ADR-0005, docs/security/threat-model.md (T16, T20)

## Problem
"Run on my laptop" said "Pictures missing: sticker_button.png, sticker.png. Cut them with ...". The old bot matched three pictures cut by hand from the owner's screen.

## Approach (and alternatives rejected)
Run and Test run now use the same signed-in browser window as Connect (`laptop/sender.py`). The page sends `POST /run {dry_run, handles}` with the streak chats not yet sent today; the helper opens each chat, opens the sticker panel and sends the first sticker, confirming by counting messages. If the sticker is not confirmed it sends a flame emoji (the default fallback). A dry run opens each chat and looks for the message box and sticker button. The page then posts the result to `POST /inbox/sends/`, which logs `Send` rows so the Streaks page shows "Sent today". A `/run` body without `handles` still takes the old picture path; the page no longer uses it. Rejected: a guided "cut pictures" button (still manual, breaks when the screen or zoom changes).

## Files touched
`laptop/sender.py` (new), `laptop/helper.py` (`handles`, `can_send`, body cap 32 KB), `laptop/scan.py` (launcher and wait made public), `streaks/services.py` (`record_laptop_sends`, `pending(fresh=)`), `inbox/views.py`, `inbox/urls.py`, `inbox/laptop_install.py`, `templates/inbox/connection.html`, `assets/js/laptop.js`, tests, docs.

## Verification (commands run + results)
- ruff clean; full suite 391 tests OK (new: `/run` by handles without pictures, bad lists, error text never leaks, sender in a real Chromium on an inbox-shaped page: sticker sent, emoji fallback, dry run sends nothing, missing chat; recording sends, own chats only).
- Headless Chromium against the running site and a real helper with only the TikTok window faked: Connect, pick streaks, Run on my laptop, "Done: 2 sent", Streaks page shows "Sent today" twice.
- Not verified: sending in the real TikTok (sticker panel names, message counting), the emoji fallback on the real site.

## Follow-ups
- `laptop/streak_bot.py`, the picture capture wizard and the old `/run` path are now unused by the page. Remove them once the new send is proven on a real account (needs your OK to delete files).
