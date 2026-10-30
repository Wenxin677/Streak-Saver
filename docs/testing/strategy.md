# Testing strategy

- Tool: Django's test runner, `uv run python manage.py test`. Lint: `uv run ruff check . && uv run ruff format --check .`.
- Everything that touches TikTok goes through a connector; tests use `FakeConnector`, so no network and no account.
- The page script is run in a real Chromium on a page shaped like the inbox (`inbox/tests/test_browser_page.py`); it skips itself where no Chromium exists.
- Time-dependent rules are tested by moving the schedule's `send_time` rather than faking the clock.

## What cannot be tested without a real account

- That `selectors.py` matches TikTok's live page (inbox rows, @names, the streak badge, the message box, the sticker panel).
- That TikTok accepts the sends and counts them for the streak.
- The Docker image and the Render Blueprint.

The first real run is therefore a manual test: connect, open the Inbox page, check the streak list against the TikTok app, then run `manage.py streak_run --once` with the schedule set to the current time and check one chat by hand.
