# T02: The import accepts a partial read

- Status: planned, not started
- Depends on: T01 merged ([README.md](README.md))
- Branch: `feat/partial-read-import`

## 1. Goal and out of scope
`POST /inbox/import/` accepts an optional `partial` flag. A partial import stores the chats it lists, but never hides a chat and never counts a miss. A full import (no flag, or `false`) behaves exactly as today, so an older helper and page keep working unchanged.

Out of scope: anything that sends `partial: true` (T03), the quick read itself (T03), the compare check (T04), any helper change other than the version bump.

## 2. Decisions made (do not reopen)
- The flag is a JSON boolean in the import body: `{"account": pk, "chats": [...], "me": "...", "partial": true}`. Missing means `false`. Reason: an older page or helper never sends it and gets today's full read.
- No migration. Reason: nothing new is stored; a partial import only skips steps.
- A partial import skips `_drop_missing` entirely (no `missed_reads` change, no hide, no badge streak set to 0). Reason: approved decision 2.
- A partial import skips `hide_non_chats`. Reason: "never hides a chat"; the Streaks page already calls it on every load (`views.inbox`), so nothing is lost.
- A partial import makes no new rename suggestion: it calls `suggest_renames(account, now, [])`, so only the existing clearing line runs. Reason: `suggest_renames` treats every chat not listed in this read as gone (`seen_at__lt=now`), which is wrong for a read that stopped early. Known cost: a non-streak chat renamed below a quick read's stop gets no "Same person?" card until it is created by a full read. Streak chats are not affected (a quick read sees every streak chat, T03).
- Places: listed chats get `position = place` as today (a partial read starts at the top, so 0..n-1 is right). Every visible chat the partial read did not list gets `position = F("position") + len(chats)`, keeping their order behind the listed ones. Reason: without it, a chat that moved to the top would share a place with an unread one.
- `account.checked_at` and `connected_at` are still set. Reason: they are shown as "Last read" on Settings, the dashboard and the profile card; a partial read is a read.
- Restoring a hidden chat that a partial read lists (`removed` with `missed_reads > 0`) still happens. Reason: it is not a hide.
- `HELPER_VERSION` is NOT bumped: this task changes the site only, and a bump would show owners an update notice with nothing new in it.

## 3. Steps in order
1. `inbox/services.py`, `_store(account, chats, changes=None, partial=False)`: after the loop, `if not partial: hide_non_chats(account)`; `suggest_renames(account, now, [] if partial else created)`; replace `if chats: _drop_missing(account, listed)` with: when `partial`, the position shift (below); else unchanged.
2. Position shift (partial only): `Conversation.objects.filter(account=account, removed=False).exclude(pk__in=listed).update(position=F("position") + len(chats))`. `F` is already imported.
3. `inbox/services.py`, `import_chats(account, raw, changes=None, partial=False)`: pass `partial` to `_store`. Docstring: one sentence on `partial`.
4. `inbox/views.py`, `import_chat_list`: `partial = data.get("partial", False) if isinstance(data, dict) else False`; if it is not a `bool`, return `JsonResponse({"error": "partial must be true or false."}, status=400)` before importing (nothing saved). Pass `partial=partial`. The reply is unchanged.
5. `laptop/helper.py`: no change. Leave `HELPER_VERSION` as it is.
6. Tests, then docs.

## 4. Interfaces
- `services.import_chats(account, raw, changes=None, partial=False) -> int` (count, unchanged). `ValueError` cases unchanged.
- `services._store(account, chats, changes=None, partial=False) -> int`. `inbox/tests/helpers.py::seed` keeps calling it without the flag.
- `POST /inbox/import/` body: new optional `partial` (bool). Errors: 400 `{"error": "partial must be true or false."}` for a non-bool (`1`, `"true"`, `null`). Reply keys unchanged: `count`, `new`, `next`, `renames`, `changed`.

## 5. Invariants and edge cases
- Full import (flag missing or `false`): byte-for-byte today's behaviour; every existing test passes unchanged.
- Partial import: no chat gets `removed=True`; no `missed_reads` goes up; no `streak_days` drops to 0 because it was not listed; `not_found_at` is cleared only for listed chats (as today).
- A listed chat that was hidden by misses (`missed_reads > 0`) comes back on a partial read; an owner-removed chat (`missed_reads == 0`) stays hidden (unchanged code path).
- A partial import on an account with no stored chats behaves like a first read (`is_new` stays false for all); nothing to hide anyway.
- A partial import followed by a full import: the full import hides and counts misses as today, from the state the partial left (`missed_reads` untouched by the partial).
- `UNPLACED` chats (never read) still sort after every read chat after the shift.
- The import is still one transaction (`_store` is `@transaction.atomic`).
- `services.not_found_candidates` reads `seen_at < account.checked_at` as "the latest read did not list it". After a partial read that holds for unlisted chats; it only matters for streak chats, which a quick read always lists (T03). Recorded as a risk for T03's reviewer, no change here.

## 6. Tests to write (by behavior)
New `inbox/tests/test_partial_read.py` (use `make_account`, `seed`, `chat` from `inbox/tests/helpers.py`; partial through `services._store(account, chats, partial=True)` or `import_chats`):
- `test_a_partial_read_hides_no_chat_without_a_streak`
- `test_a_partial_read_counts_no_miss_for_a_streak_chat` (badge streak stays, `missed_reads` stays 0)
- `test_a_partial_read_never_zeroes_a_badge_streak`
- `test_two_partial_reads_in_a_row_hide_nothing`
- `test_a_full_read_after_a_partial_read_hides_as_today` (no-streak chat hidden on that first full miss)
- `test_a_partial_read_restores_a_chat_hidden_by_misses`
- `test_a_partial_read_keeps_an_owner_removed_chat_hidden`
- `test_a_partial_read_puts_listed_chats_first_and_keeps_the_rest_in_order` (a chat moved from the bottom to the top; positions of the others keep their old order behind it)
- `test_a_partial_read_makes_no_new_rename_suggestion` (a new chat sharing a picture with an unlisted chat gets no `rename_of`)
- `test_a_partial_read_still_marks_new_chats_and_reports_name_changes` (`is_new`, `changes`)
- `test_a_partial_read_sets_checked_at`

`inbox/tests/test_import.py`, class `ImportViewTests` (its `post` helper):
- `test_partial_true_is_passed_to_the_import`; `test_partial_missing_or_false_is_a_full_read` (a missing chat is hidden); `test_a_partial_that_is_not_a_boolean_is_refused_and_saves_nothing` (`1`, `"true"`, `None`).

`laptop/test_helper_scan.py`: rename `test_status_version_is_<main>` to the new value.

## 7. Do-not list
- Do not add a model field or a migration; do not touch `inbox/migrations/`.
- Do not change `_drop_missing` itself, the two-miss rule, or the full-read path.
- Do not change what `checked_at`, `seen_at` or `not_found_candidates` mean.
- Do not make the page or `autoread.js` send `partial` (T03).
- No new dependency, no CI change, no unrelated refactor.

## 8. Acceptance criteria
- `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`: clean.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py makemigrations --check --dry-run`: "No changes detected".
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test inbox.tests.test_partial_read inbox.tests.test_import inbox.tests.test_gone_chats`: all pass.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: all pass, real output pasted.
- `git diff main -- laptop/helper.py` is empty (no helper change, no version bump).

## 9. Docs in the same PR
- ADR (next free number): "Partial reads never hide a chat" (the `partial` flag, the skipped steps, the position shift, the rename-suggestion cost, no migration).
- Change note `docs/changes/2026/<PR date>-partial-read-import.md`.
- `docs/INDEX.md`: the ADR and the change note.
- `docs/architecture/components/inbox.md`: "Chats gone from TikTok" gets a sentence on partial imports.
- `docs/architecture/components/laptop-bot.md`: the import call accepts `partial` (sent from T03 on).
- `docs/testing/strategy.md`: the new test file.
