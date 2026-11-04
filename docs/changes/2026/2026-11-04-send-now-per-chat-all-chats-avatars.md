# Send now per chat, an All chats tab, and profile pictures
- Date: 2026-11-04
- Type: feat
- Related: ADR-0009, ADR-0005, docs/security/threat-model.md (T16, T20, T21)

## Problem
The Streaks page could only send to every streak chat at once. There was no way to send one chat a flame now, no list of all chats in one place, and chats showed only a letter, not the contact's picture.

## Approach (and alternatives rejected)
- **Send now per chat.** Every row (when the chats were read at least once) has a Send now button. `assets/js/chat-send.js` talks to the laptop helper like Settings does (same saved token, `POST /run`, poll `/status`), asking it to type a flame emoji to that one chat, then posts the result to `POST /inbox/sends/` so the row says "Sent today". The helper's `/run` takes a new optional `"emoji": true` (needs `handles`; any other value is 400); `sender.handle_chat(..., emoji_only=True)` skips the sticker and counts a confirmed emoji as "sent". Without the flag nothing changes (sticker, then emoji fallback). A chat that already got a message today asks for confirmation first. Rejected: the server-side session path (the owner chose the laptop; the server cannot see TikTok's inbox in this setup).
- **All chats tab.** `?tab=all` on the Streaks page lists every chat; the other two tabs are unchanged; an unknown tab shows Streaks. "Sent today" is now worked out for whichever list is shown.
- **Profile pictures.** The scan reads each row's first `img` (`CHAT_AVATAR` in `selectors.py`) and sends its https link with the chat list. `services.clean_avatar` keeps only https links on `tiktokcdn.com`, `tiktokcdn-us.com` or `tiktokcdn-eu.com` (no user info, port 443 only, at most 1000 characters) and stores them in the new `Conversation.avatar_url` (migration `0004`, owner approved). A scan that finds no picture keeps the stored one. The page shows the picture over the letter circle with `referrerpolicy="no-referrer"`; a picture that fails (TikTok's links expire) is hidden so the letter shows, and Connect refreshes the links. The CSP `img-src` allows only those three hosts. Rejected: downloading the pictures to the site (storage, and a server-side fetch of a link from an import).

## Files touched
`inbox/models.py`, `inbox/migrations/0004_conversation_avatar_url.py`, `inbox/services.py`, `inbox/views.py`, `inbox/adapters/base.py`, `inbox/adapters/selectors.py`, `laptop/scan.py`, `laptop/sender.py`, `laptop/helper.py`, `config/settings.py` (CSP), `templates/inbox/inbox.html`, `templates/inbox/edit.html`, `assets/js/chat-send.js` (new), `assets/js/app.js`, `assets/css/app.css`, tests, docs.

## Verification (commands run + results)
- Before the change: `DEBUG=1 uv run python manage.py test` 391 OK.
- After: ruff check and format clean; `makemigrations --check` clean; full suite 404 tests OK (new: avatar link rules and storage, picture kept when a scan has none, picture and CSP on the page, All tab and unknown tab, sent-today mark, helper `emoji` flag passed on / default / refused when not a boolean or without handles, emoji-only send and dry run in a real Chromium on a TikTok-shaped page, the scan page script reads the picture link in a real Chromium, only https links survive `chats_from_rows`).
- Headless Chromium against the running site with the helper answered by a stub: the pictures loaded under the CSP (no violations), Send now fetched a token, posted `{"dry_run":false,"emoji":true,"handles":["@nha"]}`, polled, showed "Sent 🔥 to JustmeNha.", the button turned to "Sent" and the row showed Sent today; the confirmation appeared for a chat already sent to; pictures that fail to load were hidden and the letter showed.
- Not verified: the real TikTok page (the picture element and its host, typing the emoji into a real chat), a real helper (the installed helper must be updated by running the setup again, or Send now will say the helper refused the request), whether TikTok's picture links load from this site without a referrer.

## Follow-ups
- Run Connect on the real account, then check the pictures show; if not, fix `CHAT_AVATAR` in `selectors.py` (and the host list in `services.AVATAR_HOSTS` and the CSP if TikTok serves them from another host).
