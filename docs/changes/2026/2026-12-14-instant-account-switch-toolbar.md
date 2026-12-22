# Instant account switch and one-row toolbar
- Date: 2026-12-14
- Type: feat
- Related: [all accounts send and read](2026-12-13-all-accounts-send-read.md), ADR-0018

## Problem
- Switching account on the Streaks page or the dashboard Accounts box waited for the switch request and then a second request for the page, a few seconds on the hosted site.
- The Streaks page spread its buttons over a side column (Send with Nyro, Tips) and several rows.

## Approach (and alternatives rejected)
- `GET /inbox/` and `GET /` take `?as=<pk>`: the page is drawn for that one of the owner's accounts without changing the session (`inbox.services.viewed_account`; any other value falls back to the active account). Never cached (existing private-pages middleware).
- `assets/js/account-cache.js` keeps, in memory only, the other accounts' `#main` for the page on screen (fetched quietly when idle, 60 s, cleared on any write). A press on a switch button shows the cached page at once and sends the switch from the page, one at a time (newest press wins, 10 s timeout, reload on failure). Until the server answers, saves from the shown page are blocked (the session is still on the old account) and `#main` is `aria-busy`. A tab click during the switch makes the answer refetch the page. A page not cached yet uses the old path (switch, then refetch).
- Streaks page: one toolbar row with the account tabs, the filter tabs, Send now and Read chats; no side column or Tips panel; "Needs your attention" is a slim strip above a full-width grid.
- Dashboard: the account rows sit two per row, the right column is wider and the Today box is more compact. Its "Both accounts" box and box order follow the later [button clean-up](2026-12-19-dashboard-button-cleanup.md) and [week first](2026-12-20-dashboard-minimal-week-first.md) notes.
- Rejected: caching in a service worker, polling the server for the other accounts, switching the profile card inline (backlog).

## Files touched
- `inbox/services.py`, `inbox/views.py`, `streaks/views.py`.
- `assets/js/account-cache.js` (new), `assets/js/account-switch.js`, `assets/js/nav.js`, `assets/css/app.css`.
- `templates/base.html`, `templates/inbox/inbox.html`, `templates/streaks/_accounts.html`, `templates/streaks/dashboard.html`.
- Tests: `inbox/tests/test_accounts.py`, `inbox/tests/test_accounts_a11y.py`, `inbox/tests/test_views.py`, `streaks/tests/test_account_switch_browser.py`.

## Verification
- `ruff check` and `ruff format --check` clean; `manage.py test inbox streaks` (fake adapter, Chromium): 636 tests OK. Before/after screenshots at 1440 and 390 px: `/mnt/project-files/ui-cleanup/`.

## Not verified
- The real hosted site and its latency, a real helper, dark theme, the Resume and progress states and the alert strip with real data in a browser.
- Pages shown from the cache can be up to 60 s old when the change was made outside this tab.
- `hide_non_chats` still runs for a `?as=` Streaks page, so a quiet prefetch writes for that account.

## Follow-ups
- Backlog: profile card account switch without a reload.
