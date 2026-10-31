# Pause a chat; installable app
- Date: 2026-10-31
- Type: feat
- Related: none
## Problem
Every chat with a streak got the daily message and the owner could not leave one out. The site also could not be installed on a phone.
## Approach (and alternatives rejected)
- **Pause**: `Conversation.send_paused` (migration `inbox/0002_conversation_send_paused`, approved schema change). `streaks.services.pending()` filters `send_paused=False`. Each row on the Streaks page has a Pause / Resume form button posting to `toggle_pause` (login required, POST only, the chat must belong to the user's account, else 404). A paused row reads "Paused". `inbox.services._store` is untouched: `update_or_create(defaults=...)` does not list the field, so a check keeps it (tested).
- **Install**: `/manifest.json`, `/sw.js` and `/offline/` are served from `config/pwa.py`. The worker precaches `/offline/` and the static CSS, htmx, app.js and font; `/static/` GET is network first with the cached copy as a fallback; page navigations are network only with the offline page when the network fails; POST, htmx (`HX-Request`) and all other requests are not handled. Signed-in pages are never cached. `assets/js/pwa.js` registers the worker on https or localhost only and swallows errors. `base.html` gets the manifest link, the theme-color meta and the script in `<head>`.
- CSP unchanged (same-origin script; the manifest falls back to `default-src 'self'`).
- Rejected: caching pages for offline reading (they hold account data).
## Files touched
`inbox/models.py`, `inbox/migrations/0002_conversation_send_paused.py`, `streaks/services.py`, `streaks/views.py`, `streaks/urls.py`, `templates/streaks/home.html`, `config/pwa.py`, `config/urls.py`, `templates/pwa/sw.js`, `templates/pwa/offline.html`, `assets/js/pwa.js`, `templates/base.html`, `streaks/tests/test_pause.py`, `accounts/tests/test_pwa.py`.
## Verification
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all tests pass. `uv run ruff check .` and `uv run ruff format --check .` clean. `makemigrations --check --dry-run`: no changes.
- Ran the app and loaded it in Chromium via Playwright: the login page carries the CSP header, the worker registered with scope `/`, no console errors.
- Not verified: install prompts on a real phone; behaviour over https on Render.
## Follow-ups
None.
## Docs to update after merge
- `docs/INDEX.md`: add this change doc under Changes.
- `docs/architecture/components/streaks.md`: the daily send skips chats with `send_paused`; Pause / Resume button on the Streaks page.
- `docs/architecture/components/inbox.md`: `Conversation.send_paused` is owner state, kept across checks.
- `docs/architecture/overview.md`: `config/pwa.py` serves the manifest, service worker and offline page.
- `docs/security/threat-model.md`: the service worker caches only public static files and the offline page, never signed-in pages or non-GET requests; `toggle_pause` is scoped to the user's own account.
- `docs/testing/strategy.md`: new tests `streaks/tests/test_pause.py`, `accounts/tests/test_pwa.py`; real-phone install is not tested.
- `docs/backlog.md`: nothing closed.
- `README.md`: mention that the site can be installed as an app.
