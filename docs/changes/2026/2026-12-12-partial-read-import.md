# Partial read import
- Date: 2026-12-12
- Type: feat
- Related: ADR-0014, plans/chat-read-speed/T02-partial-read-server.md

## Problem
A read that stops early (the quick read, T03) would be treated as a full read: unlisted chats would count misses and be hidden.

## Approach (and alternatives rejected)
- `POST /inbox/import/` takes an optional boolean `partial`; a non-boolean gets 400. Missing or `false` is a full read, unchanged.
- A partial import skips `_drop_missing` and `hide_non_chats`, makes no new rename suggestion, and moves unlisted visible chats down by the number listed. `checked_at` is still set and listed hidden chats are still restored.
- No migration, no helper change, no `HELPER_VERSION` bump.
- Rejected: a new endpoint, storing the read kind (see ADR-0014).

## Files touched
- `inbox/services.py` (`import_chats`, `_store`), `inbox/views.py` (`import_chat_list`)
- Tests: `inbox/tests/test_partial_read.py`, `inbox/tests/test_import.py`
- Docs: ADR-0014, `docs/architecture/components/inbox.md`, `docs/architecture/components/laptop-bot.md`, `docs/testing/strategy.md`, `docs/INDEX.md`, the T02 task file

## Verification (commands run + results)
- Tests added: `inbox/tests/test_partial_read.py` (new file) and, in `ImportViewTests`, `test_partial_true_is_passed_to_the_import`, `test_partial_missing_or_false_is_a_full_read`, `test_a_partial_that_is_not_a_boolean_is_refused_and_saves_nothing`.
- `ruff check .` and `ruff format --check .` clean; `makemigrations --check --dry-run`: No changes detected; `manage.py test inbox.tests.test_partial_read inbox.tests.test_import inbox.tests.test_gone_chats`: all pass; full `manage.py test`: 805 tests, OK, none skipped (browser tests ran); `laptop/helper.py` unchanged.
- Unverified against the real site: nothing sends `partial` yet, no real read was done.

## Follow-ups
- T03 sends `partial: true`; its reviewer checks the `not_found_candidates` risk in ADR-0014.
