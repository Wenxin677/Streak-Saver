# Chat names, not last messages
- Date: 2026-12-03
- Type: fix
- Related: changes/2026/2026-12-02-faster-chat-read.md, changes/2026/2026-11-05-leave-out-lone-emoji-rows.md

## Problem
The dashboard's "New chats" listed last-message text ("Haha", "Message request accepted. You can start chatting.") as chat names. When a row's name label is not matched or not loaded, `READ_ROWS` guesses the name from the row's text, which can be the last message. For a row with no profile link and no @name that guessed text is also the chat key (`scan.chat_key`), so every new message made a new, fake chat.

## Approach (and alternatives rejected)
- `laptop/scan.py`: a row with no link, no @name and `labeled` false (its name was guessed) is left out of the chats (`guessed`, `drops_guessed`, applied by `read_chats` through `_snapshot(..., skip_guessed=True)`)
- The send (`sender.find_row`, `_snapshot_indexed`) does not skip: its tests send to name-only rows, and a chat stored under a guessed name must stay findable. Applying the skip there broke 5 `laptop.test_sender.PassDownTests` tests, so it was left off. It counts in `LAST_STATS["skipped"]` with the rows that have no key.
- Safeguard: this is done in a pass only if at least one row in that pass is trustworthy (link, @name or name label). If none is, rows are kept as before, so a wrong name selector cannot empty the list. The permanent `patient=False` behaviour is unchanged.
- "Message request accepted" and "you can start chatting" are TikTok system lines, never names: added to `SYSTEM_TEXT` (`laptop/scan.py`) and to the `system` expression in `READ_ROWS` (`inbox/adapters/selectors.py`); the two lists are kept in sync.
- `inbox/services.py` `_store`: after `hide_non_chats`, when the read is not empty, `hide_unlisted_new_chats` hides (`removed=True`, never deletes) this account's chats that are still new, have no streak (detected or typed), are not in this read and whose key does not start with "@". This clears the fake chats stored by earlier reads. No schema change.
- Helper version 23 to 24 (the helper ships `scan.py`).
- Side effect, as approved: an "Unnamed chat" row (placeholder text, no link, no @name, not labeled) is also left out when the same pass has a trustworthy row.
- Rejected: dropping only rows whose text equals the preview (misses a name guessed from another line).

## Files touched
- `laptop/scan.py`, `laptop/helper.py`, `inbox/adapters/selectors.py`, `inbox/services.py`
- Tests: `laptop/test_scan.py`, `laptop/test_helper_scan.py` (version), `inbox/tests/test_browser_page.py`, `inbox/tests/test_stale_streaks.py`
- Docs: `docs/architecture/components/inbox.md`, `docs/architecture/components/laptop-bot.md`, `docs/INDEX.md`

## Verification
- `DEBUG=1 uv run python manage.py test laptop inbox streaks`: 713 tests OK before; 727 OK after (full run), plus the reversible-hide tests below.
- New tests: guessed rows left out and counted; the system line is never a name or key; nothing trustworthy keeps every row; `read_chats` on a fake page keeps one of two; `READ_ROWS` returns `labeled` false for a row without a name label and does not read the system line as a name (real Chromium); the stale hide hides an unlisted new non-streak non-@ chat and keeps @ chats, streak chats (detected and typed), answered chats and listed chats, does nothing on an empty read, brings a hidden chat back when a later read lists it, and leaves an owner-removed chat hidden.
- `uv run ruff check .` and `uv run ruff format --check .` clean.
- Not verified: real TikTok markup was not available, so `CHAT_NAME`, the system lines and `labeled` on the live page are unverified; the tests use pages shaped like the inbox. If the name label is wrong on the real page for every row, the safeguard keeps the old behaviour (guessed names stay).

## Follow-ups
- Run Connect on a real account and check the "skipped" count in the read stats; if real chats are skipped, fix `CHAT_NAME` in `selectors.py`.
