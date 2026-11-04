# One Connect button reads your chats, then you pick the streaks
- Date: 2026-11-04
- Type: feat
- Related: ADR-0009, ADR-0005, ADR-0008, docs/security/threat-model.md (T16, T19)

## Problem
Connecting meant installing the helper, cutting three pictures and pairing, and the app still could not tell which chats have a streak because TikTok's web page does not show them.

## Approach (and alternatives rejected)
Settings has one **Connect** button. It pairs with the helper if needed, asks it to scan, shows the phase (opening, sign in, reading), posts the chat list to the site and opens the picker "Which chats have a streak?". The bot buttons, token and Close helper moved into a collapsed "Send with the bot" section; the setup downloads appear only when the helper cannot be reached. Alternatives: ADR-0009.

## Files touched
`laptop/scan.py` (new), `laptop/helper.py` (`/scan`, `can_scan`, stop/quit cover scans), `inbox/adapters/selectors.py` (page script moved here from `browser.py`, same behaviour), `inbox/services.py` (`import_chats`, tick rule in `set_streaks`), `inbox/views.py`, `inbox/urls.py`, `inbox/models.py` (`linked`), `inbox/laptop_install.py` (bundle), `pyproject.toml` and `uv.lock` (`playwright` in the laptop group), templates `connection.html`, `edit.html`, `inbox.html`, `assets/js/laptop.js`, tests.

## Verification (commands run + results)
- ruff check clean; `node --check assets/js/laptop.js` ok.
- `DEBUG=1 uv run python manage.py test`: 374 tests OK (new: import service and view incl. CSRF, size and bad input; picker ticks; helper `/scan` auth, phases, one-at-a-time, stop, errors never leak text; `scan.py` pure parts and the page script in a real Chromium).
- Headless Chromium against the running site and a real helper (only the TikTok window replaced by a fake scan): Connect showed the opening, sign-in and reading messages, posted the chats, and landed on the picker.
- Existing tests changed on purpose: the bundle file list and Settings page text.
- Not verified: opening a real TikTok window, sign-in, whether TikTok accepts an automated Chrome, the real Messages page names, the Connect flow in a real browser against a real helper, an old helper without `/scan` (the page shows "out of date").

## Follow-ups
- Run Connect on a real laptop and a real account; fix `selectors.py` from what it reads.
- Decide whether to keep the server-side cookie connection code now that Connect no longer uses it.
