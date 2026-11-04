# New Settings page, trimmed dashboard, no Auto-reply page, fire emoji by default
- Date: 2026-11-04
- Type: feat
- Related: ADR-0009

## Problem
Configuration was spread over the dashboard (What to send), the Settings page (laptop bot) and a separate Auto-reply page the owner will build later. Switching tabs swapped and re-rendered the whole page, and Connect had to be pressed each time to read the chats. A sticker was the default message, but the working path is the flame emoji.

## Approach (and alternatives rejected)
- **Settings** now has the look of the Reel Generator's Settings: a section list on the left (TikTok, What to send, Laptop helper), rows in one bordered card per section, Signika, the same orange accent. `assets/css/settings.css` is scoped to `.set`, so no other page changes; the colours are that project's tokens redefined inside `.set`, light and dark. The three Signika weights and their licence were copied from that project into `assets/fonts/`. `assets/js/settings.js` shows one section at a time and keeps it in the address (`#sending`); without script all sections show.
- **Dashboard** keeps the hero, the four figures, Top streaks and Send now. What to send moved to Settings (its save redirects to `/inbox/tiktok/#sending`). The week chart and the Recent sends list are gone from the dashboard (the Send now card still lists each chat's result).
- **Auto-reply** page, its tab, view, form and template removed. Kept for the later work: the `Schedule` model (it also holds the send settings), `streak_run`, the cron endpoint and `SCHEDULE_ENABLED`.
- **Fire emoji by default**: `Schedule.kind` now defaults to emoji, and migration `streaks/0003` switches rows that still said sticker (the default change itself touches no table). The laptop's Run on my laptop sends `emoji: true` while the setting is Emoji.
- **Auto-read** (`assets/js/autoread.js`): when the site is opened, the account was connected before, the helper token is in this browser, the Settings switch is not off and the last read is over 30 minutes old, the page asks the helper to scan, posts the chats to `/inbox/import/` and shows a toast; on Streaks and the dashboard the new list is swapped in. It never triggers the Allow prompt or a first sign-in, and if TikTok asks to sign in it stops the window and says so. Not possible: reading the owner's own default-browser session from a web page (browsers isolate sites); the helper's Chrome/Edge window with its own saved login is the closest, and it needs a sign-in only once.
- **Smoother tabs**: the tab links swap only `#main` (`hx-select`), so the header, profile dialog and tab pill stay; the pill and the page dim move at the click; the count-up is 0.6 s (was 0.9 s); the dashboard no longer renders the 600-option time-zone list (36 of its 40 KB). A failed tab request falls back to a normal page load. Rejected: caching pages for a few seconds (would replay toasts and stale state), a vendored preload extension (new dependency).

## Files touched
`templates/base.html`, `templates/inbox/connection.html`, `templates/inbox/_account_card.html`, `templates/streaks/dashboard.html`, `templates/streaks/_send_panel.html`, `templates/streaks/schedule.html` (deleted), `assets/css/settings.css`, `assets/css/app.css`, `assets/js/ui.js`, `assets/js/settings.js`, `assets/js/autoread.js`, `assets/js/laptop.js`, `assets/fonts/Signika-*`, `accounts/context_processors.py`, `inbox/views.py`, `streaks/views.py`, `streaks/urls.py`, `streaks/forms.py`, `streaks/models.py`, `streaks/migrations/0003_default_to_emoji.py`, tests, docs.

## Verification (commands run + results)
- ruff check and format clean.
- Django tests for `streaks`, `inbox` (changed modules) and `accounts`: see the run in the commit; the removed Auto-reply tests were deleted with the page, sticker-rule tests now set `kind=STICKER`.
- Headless Chromium on the running app (fake connector): Settings swap 220 ms locally without a document reload, title and active tab update, the tab pill and the profile dialog work after several swaps, section list and `#sending` hash work, phone width reads well. A fake helper on port 18765 showed auto-read calling `/status`, `/scan`, then importing, once per 30 minutes, nothing with the switch off or no token; the laptop Run sent `{"emoji":true,...}`.
- Not verified: auto-read and Run against the real TikTok and a real helper (Private Network Access in real browsers), the speed-up on the hosted site (measured only locally), the installed PWA.

## Follow-ups
- Auto-reply feature (backlog).
- Auto-read opens the helper's TikTok window each time it runs; a quieter way needs the helper to read without a visible window, which TikTok may refuse.
