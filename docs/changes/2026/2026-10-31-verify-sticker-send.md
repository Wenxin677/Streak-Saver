# Check that a sticker really went out
- Date: 2026-10-31
- Type: fix
- Related: none
## Problem
`BrowserConnector.send()` clicked the sticker button and the first sticker, then returned. Nothing confirmed a message appeared, so a broken sticker panel was logged as "Sent", the emoji fallback in `streaks.services.send_one` never ran, and the streak was lost silently.
## Approach (and alternatives rejected)
- Count the message elements (`MESSAGE_ITEM`) in the open chat before and after. Success means the count grew within `STEP_WAIT_MS`; otherwise `TikTokError("TikTok didn't send the sticker.")`, so the existing fallback sends the emoji.
- The emoji path gets the same count check, after the existing "box is empty" check (error text "TikTok didn't send the message.").
- Before counting, the chat settles: the count is polled every 250 ms until unchanged for 1 s, at most 3 s. This stops a message arriving at the same moment from being mistaken for ours.
- Fail-safe for a wrong selector: if `MESSAGE_ITEM` matches zero elements before and after, nothing can be verified. A sticker then raises "Couldn't confirm the sticker was sent." so the emoji fallback runs; an emoji falls back to the existing "box is empty" check alone and logs one warning ("Message selector matched nothing; send not verified"). The count rules apply only when the selector matches at least one element. This stops a stale selector from failing every send.
- `send()`'s signature, the streaks fallback and `fake.py` are unchanged. No new module constants or imports; the settle timings are keyword defaults of a private helper so tests can shorten them.
- Rejected: reading the last message text (fragile against TikTok markup).
## Files touched
`inbox/adapters/browser.py` (`send()` body, two private helpers), `inbox/adapters/selectors.py` (`MESSAGE_ITEM`), `inbox/tests/test_browser_send.py` (new).
## Verification
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all tests pass, including 6 new ones that run in real Chromium (sticker/emoji, message added or not, selector matching nothing).
- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- Not verified: `MESSAGE_ITEM` against the real TikTok page (a best guess, like the other selectors); needs a real account and `manage.py tiktok_snapshot`.
## Follow-ups
Check `MESSAGE_ITEM` on the live page; if it matches nothing, stickers fall back to the emoji and emojis are only checked by the empty box.
## Docs to update after merge
- `docs/architecture/**`: note that `send()` confirms delivery by counting `MESSAGE_ITEM` elements before and after.
- `docs/security/**`: nothing.
- `docs/backlog.md`: close "sticker send is not verified"; add "verify `MESSAGE_ITEM` on the live site".
- `README.md`, `.env.example`: nothing.
