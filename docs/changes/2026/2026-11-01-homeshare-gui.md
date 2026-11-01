# New GUI: floating pill bar, blue pill buttons, hero
- Date: 2026-11-01
- Type: feat
- Related: none
## Problem
The signed-in pages used a dark-ink, small-radius look. The owner asked for the look of a reference landing page: grey ground, white floating pill bar, blue pill buttons, a highlighted headline and a hero with a phone card.
## Approach (and alternatives rejected)
- Tokens in `assets/css/app.css`: new `--bg`, `--soft`, `--line`, `--views` (blue), plus `--hl` and `--hl-ink` for the headline highlighter, in light and both dark blocks. Dark mode keeps its palette.
- A closing override section restyles the bar, tabs, buttons, cards and adds `.hero`, `.phone`, `.pill`, `.float-badge`.
- `templates/streaks/home.html`: the intro becomes a hero. The phone card shows the signed-in username, the streak count, the connection state and the top three streaks, all from the existing context. No view changes.
- `config/pwa.py` background colour follows `--bg` (a test requires it).
- Rejected: rewriting the stylesheet (1000+ lines, other pages depend on it); copying the reference's images or logo.
## Files touched
`assets/css/app.css`, `templates/streaks/home.html`, `templates/base.html`, `config/pwa.py`.
## Verification
- Full test run: 190 tests, 1 failure (manifest colour), fixed in `config/pwa.py`; `uv run python manage.py test accounts` then passes. `ruff check` clean. The full suite was not re-run after the fix.
- Rendered the Streaks page in Chromium at desktop and phone width with demo data.
- Not verified: dark mode on every page; the Inbox, Auto-reply and Settings pages were not viewed.
## Follow-ups
Check the other pages in the new look.
