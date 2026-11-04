# ADR-0005: A local helper lets the Settings page start the laptop bot
- Status: accepted (starting and token pasting superseded by ADR-0006)
- Date: 2026-11-02

## Context
The laptop bot (`laptop/streak_bot.py`) moves the owner's mouse, so the Render site cannot run it. The owner still wants a button on the Settings page. A web page may not start programs, but it may call a server on `127.0.0.1`. That server is a risk of its own: any web page, and any local process, can try to reach it and make the mouse click.

## Decision
`laptop/helper.py` is a standard-library HTTP server the owner starts by hand (`--site <origin>`). It:
- binds to `127.0.0.1` only, on port 18765 (`--port`; the site's CSP follows `LAPTOP_HELPER_PORT`);
- answers only when all three hold: `Host` is `127.0.0.1:<port>` or `localhost:<port>` (stops DNS rebinding), `Origin` equals `--site` exactly (a missing one is refused on every method), and `Authorization: Bearer <token>` matches in constant time. Anything else gets an empty 403;
- keeps the token in `<config dir>/streak-saver/helper-token` (mode 600), prints it once on creation, and the owner pastes it into the page once (browser `localStorage`, optional);
- answers the CORS preflight for the one origin, with `Access-Control-Allow-Private-Network: true`;
- runs one `streak_bot.Bot` at a time in a background thread (409 when busy), caps the request body at 1 KB, requires an explicit `dry_run` true or false, and returns only fixed, user-safe text.

The page script is a static file (`assets/js/laptop.js`; CSP allows no inline script) and the CSP gains `connect-src 'self' http://127.0.0.1:<port>`. A guided `capture` command in the same file cuts the three pictures.

## Alternatives considered
- **A browser extension or native messaging host**: stronger origin binding, but a new install and packaging path for one button. Rejected for now.
- **A custom URL scheme (`streaksaver://run`)**: no listening port, but no result back to the page, and every web page can trigger it. Rejected.
- **A web server on the laptop with no token (Origin check only)**: `Origin` is set by browsers, not by other local programs, so any local process could start a run. Rejected; the token covers that.
- **Keep only the terminal command**: safest, and still supported; the button is optional.

## Consequences
- Good: one click from the Settings page, status and counts shown there, nothing sent to the server, no new dependency.
- Good: the request logic is separate from the sockets and is tested without a screen.
- Bad: a listening port on the laptop for as long as the helper runs. A malicious program running as the same user can read the token file and start a run; that user could click anyway, so this is accepted (see threat model T16).
- Bad: browser rules for web pages calling loopback (Private Network Access, mixed content) differ by browser and version and have not been checked on a real laptop. Safari in particular may block an https page calling `http://127.0.0.1`.
- Bad: changing the port needs the helper started with `--port` and `LAPTOP_HELPER_PORT` set on the site to match.
