# Dashboard, Streaks page, profile card and motion
- Date: 2026-11-01
- Type: feat
- Related: [2026-11-01-homeshare-gui.md](2026-11-01-homeshare-gui.md)
## Problem
The top bar had Streaks, Inbox, Auto-reply and Settings. The owner wanted a dashboard first, the Inbox renamed Streaks with a streak / no-streak split, a profile card next to Log out, and motion on the tabs and the dashboard.
## Approach (and alternatives rejected)
- Nav (`accounts/context_processors.py`): Dashboard, Streaks, Auto-reply, Settings. URL names and paths are unchanged (`home` at `/`, `inbox:inbox` at `/inbox/`), so links and the service worker keep working.
- Dashboard (`streaks.views.home`, `templates/streaks/dashboard.html`, renamed from `home.html`): total streaks, replied today, not replied yet, paused, an answered-today ring, sends for the last 7 days, top streaks, then Send now, What to send and Recent sends. "Not replied yet" excludes paused chats that were not sent. No model or schema change.
- Streaks page (`inbox.views.inbox`, `templates/inbox/inbox.html`): two options, Streaks (default) and No streak (`?tab=other`). Each streak row shows sent today / not sent today and the Pause / Resume button that used to sit on the old home page. The `?streaks=1` filter is gone.
- Profile card: an oval chip (initial as the photo placeholder, and the username) next to Log out opens a `<dialog>` with streak count, best streak, chat count, last check and the connection state. The TikTok handle is not stored anywhere, so the app username is shown and the card says so. The numbers are loaded when the card opens (`inbox:profile`, a small HTML fragment fetched with htmx), so ordinary page loads run no extra queries; a first version ran four extra queries on every page, which is slow on a remote database.
- Motion (`assets/js/ui.js`, same-origin script, CSP unchanged; values are set through CSSOM, never `style` attributes): the tab pill slides from the previous tab to the current one (pill moves on click, before the next page loads); tabs lift on hover; numbers count up, the ring and bars fill; bars show their value on hover or focus; stat cards tilt; the profile card pops in. All of it stops under `prefers-reduced-motion`, and the pages work without the script.
- Other pages (Streaks, Auto-reply, Settings, log in): same tokens, pill segmented control, rounded inputs, kicker pill.
- Rejected: parallel sessions (every piece edits the same nav, stylesheet and templates, so merging would cost more than it saves); storing the TikTok handle (needs a schema change and a real-account check).
## Files touched
`accounts/context_processors.py`, `streaks/views.py`, `inbox/views.py`, `templates/base.html`, `templates/streaks/dashboard.html`, `templates/inbox/inbox.html`, `assets/js/ui.js`, `assets/css/app.css`, `inbox/tests/test_views.py`, `streaks/tests/test_views.py`, `streaks/tests/test_pause.py`.
## Verification
- Tests changed because the behaviour moved, not weakened: the chat list and the paused row are now checked on the Streaks page; a new dashboard test checks the counts.
- Full suite: 190 tests pass. `ruff check` and `ruff format --check` clean.
- Rendered the Dashboard, Streaks, No streak, Auto-reply, Settings pages and the profile card in Chromium (desktop light, desktop dark, phone) with demo data.
- Not verified: the animations were not watched in a real browser, only the end states; a day with real sends (the demo had none, so the bar chart shows empty bars); the sign-in and error pages.
## Follow-ups
Read the TikTok handle during a check so the profile card can show it.
