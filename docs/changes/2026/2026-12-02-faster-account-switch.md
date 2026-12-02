# Faster account switch from the profile card
- Date: 2026-12-02
- Type: perf
- Related: [profile card switcher](2026-11-27-profile-card-account-switcher.md), [profile card loads ahead](2026-11-29-profile-card-loads-ahead.md)

## Problem
- After a tap on "Use <account>" the card was ready about 1.8 s later (2.3 s at 100 ms latency). The server was not the cause (switch 4 to 6 ms, card 7 to 9 ms). Most of the time was the 3D pet working on the main thread after the reload, delaying the card request's response by over a second, and the card was then fetched in a second round trip after the reload.

## Approach
- The switch answer (htmx only) is now `200` with the new account's card HTML and `HX-Refresh: true` (was `204`). `profile-card.js` keeps that HTML in `sessionStorage` (`profileCardHtml`, taken and removed on the next load) and, after the reload, puts it in `#profile-body` and opens the card at once: no second request, no "Loading…".
- The reloaded page sets `data-card-reopen` on `<html>`; `streak-pet.js` then starts the pet 600 ms later, so the card opens first.
- On a tap the card says "Switching to <name>…" and the old page's pets pause (`nyro:pause`) so the click is answered at once; a failed switch resumes them (`nyro:resume`).
- A full reload is kept: page scripts read the account once at load, so swapping the page in place could send chats to the wrong account.

## Files touched
- `inbox/views.py` (`_render_profile` shared by `profile` and `account_switch`), `assets/js/profile-card.js`, `assets/js/streak-pet.js`.
- Tests: `inbox/tests/test_accounts.py` (200 and the card in the answer), `inbox/tests/test_page_transitions.py` (new: a switch reopens the new account's card with no `/inbox/profile/` request).

## Verification
- Benchmark (headless Chromium, gunicorn, 2 accounts with 80 chats, warm cache, median of 7, ms from click to the card open on the new account and filled in):

| | before | after |
|---|---|---|
| no throttle | 1807 | 289 |
| 100 ms latency | 2306 | 543 |

- Ruff check and format clean; `inbox.tests.test_accounts`, `inbox.tests.test_views`, `inbox.tests.test_page_transitions`: all OK (real Chromium).

## Not verified
- A real GPU, a phone or a slow CPU, Neon Postgres latency, Render cold start and gzip/HTTP/2 (the benchmark used software WebGL, which probably inflates the "before" figure).
- The full test suite (only the three modules above were run).
- A real Nyro helper, dark mode, a phone-width screen.
- The pet appears up to about 0.6 s later after a switch.

## Review follow-up
- A code review found no major issues. The stored card now carries its account and time and is dropped when older than 30 s or for another account (then the card is fetched as before); the file header comment now says where the injected HTML comes from.
- Known gap: the injected card fires no htmx settle events, so a Send now / Read chats label could lag one poll if a run was already going when the page loaded (switching is blocked while a run is busy). No test covers a failed switch, blocked storage or a stale stash.
