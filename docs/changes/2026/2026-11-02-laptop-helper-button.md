# Run the laptop bot from the Settings page
- Date: 2026-11-02
- Type: feat
- Related: ADR-0005, docs/architecture/components/laptop-bot.md, docs/security/threat-model.md (T16)

## Problem
The laptop bot is started from a terminal; the Settings page could only describe the steps. The Render site cannot control the laptop's mouse. Cutting the three pictures by hand was also fiddly.

## Approach (and alternatives rejected)
- `laptop/helper.py`: a stdlib HTTP helper on `127.0.0.1` that starts `streak_bot.Bot` in a background thread. Token + exact Origin + loopback Host on every request; preflight with Private Network Access header; one run at a time; 1 KB body cap. Pure `HelperCore.handle` separated from the socket handler.
- `helper.py capture`: terminal wizard that cuts the three pictures from two hovered corners, using `RealScreen`'s scale; pure corner, scale and size functions.
- Settings page: "Run on my laptop" and "Test run (sends nothing)" buttons, a token field kept in `localStorage` (try/catch), and a status area (`assets/js/laptop.js`, a static file because the CSP forbids inline script). CSP gains `connect-src 'self' http://127.0.0.1:<port>` (`LAPTOP_HELPER_PORT`, default 8765). Manual steps and the cookie section are unchanged.
- Rejected: browser extension, custom URL scheme, Origin-only check (see ADR-0005). No dependency added.

## Plan simulations
Helper not running (page shows the start command); wrong token (403, page says so); wrong or missing Origin (403, no CORS headers, so the page sees a network error and shows the same "cannot reach" text); double click (button disabled, helper answers 409); dry run (`dry_run: true` passed through, nothing sent); missing pictures (422 with names, page shows the capture command); laptop asleep (the helper is paused, the page reports it cannot reach it, or "lost contact" mid-run); DNS rebinding (a `Host` other than `127.0.0.1:<port>` or `localhost:<port>` is refused).

## Files touched
`laptop/helper.py`, `laptop/test_helper.py`, `assets/js/laptop.js`, `assets/css/app.css`, `config/settings.py`, `inbox/views.py`, `templates/inbox/connection.html`, `inbox/tests/test_manual_streaks.py`, docs (this note, ADR-0005, laptop-bot, threat model, INDEX).

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test`: 294 tests, OK (64 in `laptop`, 4 new Settings page tests).
- `uv run ruff check .`: all checks passed. `uv run ruff format --check .`: 92 files already formatted. `DEBUG=1 uv run python manage.py makemigrations --check --dry-run`: no changes detected.
- Headless Chromium against a local Django server and the helper with a fake bot (not committed): no token, wrong token, running (buttons disabled), done with counts, saved token after reload, Forget, helper not running, missing picture all showed the right text; no CSP violation.
- Not verified: the real screen, real TikTok, the capture wizard on a real display, real-browser Private Network Access and mixed-content behaviour for an https page calling `http://127.0.0.1` (the smoke test was http to http on loopback), Safari.

## Follow-ups
- Run it on the real laptop: capture, dry run, real run; check the browser's Private Network Access prompt or block, and Safari.
- If the Private Network Access behaviour blocks the button in the owner's browser, fall back to the terminal command (still supported).
