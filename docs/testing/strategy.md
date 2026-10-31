# Testing strategy

- Tool: Django's test runner, `uv run python manage.py test`. Lint: `uv run ruff check . && uv run ruff format --check .`.
- Everything that touches TikTok goes through a connector; tests use `FakeConnector`, so no network and no account.
- The page script is run in a real Chromium on a page shaped like the inbox (`inbox/tests/test_browser_page.py`); it skips itself where no Chromium exists.
- Browser tests on pages shaped like TikTok (skipped without Chromium): the page script and scrolling (`test_browser_page.py`), send confirmation (`test_browser_send.py`), page reuse (`test_browser_reuse.py`), the dry run (`test_check_dry_run.py`).
- Outside services are never called: Telegram is patched (`streaks/tests/test_alerts.py`); the cron endpoint's thread is swapped (`streaks/tests/test_cron.py`).
- CI (`.github/workflows/ci.yml`) runs ruff, the migration check and the tests on every pull request.
- Time-dependent rules are tested by moving the schedule's `send_time` rather than faking the clock.

## What cannot be tested without a real account

- That `selectors.py` matches TikTok's live page (inbox rows, @names, the streak badge, the message box, the sticker panel).
- That the guessed selectors `MESSAGE_ITEM`, `CHAT_LIST` and `CHAT_PROFILE_LINK` match, and that the list loads more rows on scroll.
- A real Telegram message, the GitHub Actions timer, and installing the app on a phone.
- That TikTok accepts the sends and counts them for the streak.
- The Docker image and the Render Blueprint.

The first real run is therefore a manual test: connect, press Test connection (its dry run must show three ok steps), open the Inbox page, check the streak list against the TikTok app, then run `manage.py streak_run --once` with the schedule set to the current time and check one chat by hand.
