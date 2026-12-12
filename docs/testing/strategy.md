# Testing strategy

- Tool: Django's test runner, `uv run python manage.py test` (set `DEBUG=1` locally). Lint: `uv run ruff check . && uv run ruff format --check .`.
- The server never talks to TikTok, so no test needs a network or an account. Chats are seeded the way the laptop import stores them (`inbox/tests/helpers.py::seed`) or through `POST /inbox/import/`.
- The laptop helper, scan and sender are tested with fakes (`laptop/test_*.py`, run by the same command).
- The page script (`selectors.READ_ROWS`) is run in a real Chromium on a page shaped like the inbox (`inbox/tests/test_browser_page.py`); it skips itself where no Chromium exists.
- Outside services are never called: Telegram is patched (`streaks/tests/test_alerts.py`).
- The tab preload, on page open and on intent (`assets/js/preload.js`), is run in a real Chromium against the live test server (`inbox/tests/test_preload_tabs.py`); it skips itself where no Chromium can start.
- The dashboard's change notices as pop-ups (`assets/js/change-toasts.js`: timer, hover pause, x, dismissal saved by `fetch`, reduced motion) are run in a real Chromium against the live test server (`inbox/tests/test_change_toasts.py`).
- Moving between tabs (`assets/js/nav.js`: Back and Forward, scroll, quick clicks, progress bar, slide direction, layout shift, reduced motion) is run in a real Chromium against the live test server (`inbox/tests/test_page_transitions.py`). That server answers one request at a time, because it shares one in-memory SQLite connection between threads and quick clicks otherwise make SQLite fail; production has a connection per thread.
- The sign-in page's living room (`data-room="login"`) is drawn in a real Chromium (SwiftShader) against the live test server (`accounts/tests/test_login_room.py`): no script or console errors, the hour's phase is set, and with reduced motion two screenshots 2 s apart are identical. It skips itself without Chromium or WebGL 2.
- The read timing log: `laptop/test_scan.py` (read times exist, the end time covers the quiet rounds, `_scan_once` adds launch, load and total), `laptop/test_helper_scan.py` (`stats.times` passed through, bad values dropped, helper version), `inbox/tests/test_read_times.py` (Settings line in a real Chromium with a fake `fetch`: shown, save time from this browser, hidden for an old helper, never HTML) and `inbox/tests/test_autoread_progress.py` (save time stored after an import). The numbers a real read gives are not tested.
- The partial import: `inbox/tests/test_partial_read.py` (no hide, no miss, no streak zeroed, restore of hidden listed chats, owner-removed stays hidden, positions, no rename suggestion, `checked_at`) and three view tests in `inbox/tests/test_import.py` (`partial` passed on, missing or false is a full read, a non-boolean is refused with nothing saved). No real read sends `partial` yet.
- CI (`.github/workflows/ci.yml`) runs ruff, the migration check and the tests on every pull request. It installs Chromium (`playwright install --with-deps chromium`), so the browser tests run there instead of skipping.

## What cannot be tested without a real account

- That `selectors.py` matches TikTok's live page (inbox rows, @names, the streak badge, the message box, the sticker panel).
- That the guessed selectors `MESSAGE_ITEM`, `CHAT_LIST` and `CHAT_PROFILE_LINK` match, and that the list loads more rows on scroll.
- That TikTok keeps the helper's own browser window signed in, accepts the sends and counts them for the streak.
- A real Telegram message, installing the app on a phone, and the helper installer on a real Mac and Windows PC.
- The helper's one-click update restart under launchd (Mac) and the Startup script (Windows); the update was run end to end only with a helper started by hand.
- The Docker image and the Render Blueprint.

The first real run is therefore a manual test: install the helper, press Connect, sign in in the window, tick the streak chats, press Send now and check one chat in the TikTok app.
