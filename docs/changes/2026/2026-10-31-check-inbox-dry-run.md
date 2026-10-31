# Check inbox now, and a dry-run send check in Test connection
- Date: 2026-10-31
- Type: feat
- Related: ADR-0003
## Problem
The Inbox page had no way to refresh, and its empty state said the worker reads the inbox at the set time, which is wrong while the schedule is off. Test connection proved the inbox loads, not that a send could work, so the first real run was a manual test.
## Approach (and alternatives rejected)
- **Inbox page**: a "Check inbox now" button calls `checks.start(account)`; a small panel polls `inbox:check_status` every 2 s (htmx, like the account card). When the check ends, the status response sets `HX-Refresh: true`, so the list reloads once (the reloaded page is not running, so polling stops). Empty state: connected shows "Nothing has been read yet. Press Check inbox now."; not connected keeps the connect link.
- **Dry run**: `Connector.probe()` opens the first chat, waits for the message box and looks for the sticker button. It never clicks the button, types or presses Enter. It returns `(label, ok)` steps; a missing element is `ok=False`, a sign-out raises `TikTokError`. Test connection runs it after a successful check, on the same connector. `FakeConnector.probe()` returns all ok.
- `checks.start(account, probe=False)`; the Settings card passes `probe=True`, the Inbox button does not. `execute(account_id, connector=None, probe=False)`. When probing it makes the connector itself if none was given and closes it in a `finally`.
- The whole `execute` runs inside `one_at_a_time("streak-run:<pk>")`, the key `streaks.services.send_today` takes (written as a literal; inbox does not import streaks), so a dry run never overlaps a send. If the lock is held, the busy note is set and the running marker is cleared.
- The result is cached under `inbox-test-probe:<pk>` for `MARKER_SECONDS` and shown in the card as ok / not found, with "Nothing was sent."
- **Probe flag and `launcher`**: the existing tests in `test_connect_view.py` swap `launcher` for `list.append` and then press Test connection (now `probe=True`), so any extra argument would break them. The flag therefore rides on the running marker (`"probe"` instead of `True`) and `_in_thread` reads it; `launcher` still takes only the account id. Rejected: a keyword argument on `launcher`.
## Files touched
`inbox/checks.py`, `inbox/views.py`, `inbox/urls.py`, `inbox/adapters/{base,fake,browser}.py`, `templates/inbox/{inbox,_account_card,_check_panel}.html`, `inbox/tests/test_check_dry_run.py`.
## Verification (commands run + results)
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all tests pass.
- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- Not verified: `probe()` against the real TikTok page (only a `set_content` page in Chromium).
## Follow-ups
None.
## Docs to update after merge
- `docs/architecture/**`: inbox has a dry run (`Connector.probe`) run by Test connection under the `streak-run:<pk>` lock; the Inbox page has a Check inbox now panel (`inbox:check`, `inbox:check_status`).
- `docs/testing/strategy.md`: add `inbox/tests/test_check_dry_run.py` (probe on a `set_content` page, skipped without Chromium).
- `docs/security/**`: the probe sends nothing (no click on the sticker button, no typing, no Enter); no new secrets or env vars.
- `docs/backlog.md`: close "Inbox page cannot refresh" and "Test connection does not prove a send" if listed.
