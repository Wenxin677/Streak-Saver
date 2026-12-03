# Send only to the chats still waiting
- Date: 2026-12-02
- Type: feat
- Related: [streaks](../../architecture/components/streaks.md), [one Send now button](2026-11-04-one-send-now-button.md), [chat not found pop-up](2026-11-18-read-progress-renames-not-found-own-name.md)

## Problem
When 51 of 52 streaks were sent and one chat could not be reached (a renamed contact, for example), the only way to retry was Send now, which offers every streak chat again. There was no way to send to just the one still waiting.

## Approach (and alternatives rejected)
- `streaks/views.py` (`home`): adds `waiting_chats` (streak chats not sent today, not paused, longest streak first) and `waiting_handles`.
- Dashboard, two controls that send to the waiting chats only:
  - **Menu beside Send now** (`_send_all.html` with `split=True`): an arrow opens a list with "Only <name>" for up to five waiting chats, "and N more waiting", and "All N waiting" when more than one waits. It opens upward so the stage does not clip it. Closes on an outside click or Escape.
  - **Nyro's bubble** (`dashboard.html`, `.pet-ask`): replaces the "Zzz, finish today's streaks" line while chats wait: "<name> is still waiting." with a "Send only to <name>" button, or "N chats are still waiting." with "Send to the N waiting". It is always visible and its button works (the old bubble only shows on hover and ignores the pointer).
- `assets/js/send-all.js`: `data-send-only="<handle>"` sends to one chat; `data-send-only-list="<json node id>"` sends to the list in that node. Both start the same run as Send now (same helper, token, progress, record and "Chat not found" handling), and are disabled while a run is going.
- Send now is unchanged and still sends to every streak chat; the page still has exactly one `data-send-all` button.
- No schema, API or dependency change. One icon (`i-chevron-down`) added to the sprite.
- Rejected: a "Still waiting" card in the right column, and a grid of streak tiles (both prototyped; the owner chose the menu and Nyro's bubble); a new server endpoint (the helper already takes a list of handles).

## Files touched
- `streaks/views.py`, `templates/streaks/dashboard.html`, `templates/streaks/_send_all.html`, `templates/base.html`, `assets/css/app.css`, `assets/js/send-all.js`.
- Tests: `streaks/tests/test_send_only.py` (who is waiting, menu, bubble, escaping, unlinked account), `streaks/tests/test_send_only_browser.py` (Chromium against a fake helper: which handles are sent, menu open/close, disabled during a run).

## Verification
- Ruff check and format clean; `makemigrations --check` shows no changes.
- New tests: 24 pass. Full suite (`manage.py test`): 712 tests OK.
- Looked at the real dashboard in Chromium with seeded chats: bubble and menu render and the page has no script errors.

## Not verified
- A real send through the laptop helper to TikTok (needs a signed-in TikTok window).
- The phone-width layout of the bubble and the menu, and the dark theme.

## Follow-ups
- A chat renamed in TikTok still cannot be found until the "Same person?" card is confirmed; "Send only" does not change that.
