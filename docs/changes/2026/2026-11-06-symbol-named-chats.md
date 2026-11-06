# Chats named only by symbols, and times read as names
- Date: 2026-11-06
- Type: fix
- Related: [Leave out rows named by a lone emoji](2026-11-05-leave-out-lone-emoji-rows.md), [Chats with no name](2026-11-06-unnamed-chats-and-undo-tile.md)

## Problem
1. Chats named "^.^" or a single emoji (a dog) were dropped as "lone emoji" rows, so they never reached the Streaks list or Send now.
2. A chat with a picture, no name and the last message "Shared a video" got the time text ("· 10:57") as its name, because a leading dot slipped past the "starts with a digit" check.

## Approach
- `READ_ROWS` returns `labeled`: the name came from the row's own name label (and is not the last message).
- `symbol_name` (`laptop/scan.py`): a labeled name with no letter or digit and no link or @name is a real name. Such chats are kept and keyed `~name` (`~name#2` for repeats), so the server's `not_a_chat` keeps them; Send now builds the same key through `_snapshot_indexed`.
- Names that start with a separator then a digit, or are only separators, are never read as a name, so the nameless row becomes "Unnamed chat".
- Helper version 17.
- Rejected: keeping every lone-emoji row (the junk rows came from last messages, not from the name label).

## Files touched
`inbox/adapters/selectors.py`, `laptop/scan.py`, `laptop/helper.py`, `inbox/services.py`, `laptop/test_scan.py`.

## Verification
- `DEBUG=1 uv run python manage.py test laptop inbox streaks`: all passed except the new browser test, which caught the time-as-name bug; fixed, then `laptop.test_scan inbox.tests.test_remove_new inbox.tests.test_import`: 80 tests OK. ruff check and format clean.
- Not verified against the real TikTok page: the tests use markup built to match the screenshots.
