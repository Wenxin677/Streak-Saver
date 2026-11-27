# Dashboard shows new, renamed and missing chats from stored state
- Date: 2026-11-27
- Type: feat
- Related: [inbox component](../../architecture/components/inbox.md), [streaks component](../../architecture/components/streaks.md)

## Problem
- New chats, contacts whose name or picture changed, and streak chats Nyro could not find were only told to the owner in a toast or pop-up. A reload lost them.

## Approach (and alternatives rejected)
- Store the facts on `Conversation` and render them on the dashboard. Migration `inbox/0010_conversation_change_notices` (owner approved) adds `not_found_at`, `renamed_from` and `renamed_at`.
- `not_found_at`: set by `not_found_candidates` for the streak chats a send reported missing; cleared by a read that lists the chat, a good send, removal, or Dismiss.
- `renamed_*`: set in `_store` when a matched chat's name differs or its picture file differs. The picture is compared with `picture_file` (not the raw link) because TikTok's links change size and expiry on every read; the raw comparison would flag every chat each time. A second rename keeps the original old name; a change back clears it.
- The dashboard only reads: look-alikes come from the read-only `look_alikes_for`, so no rename suggestion is created by a page load.
- Rejected: a new notices table (more layers than three nullable fields need).

## Files touched
- `inbox/models.py`, `inbox/migrations/0010_conversation_change_notices.py`: three fields.
- `inbox/services.py`: `_change_notice`, `look_alikes_for`, `dismiss_change`, `dismiss_not_found`; `_store`, `not_found_candidates`, `remove_chat`, `merge_chats` set or clear the fields.
- `streaks/services.py`: a good send clears `not_found_at`.
- `inbox/views.py`, `inbox/urls.py`: `dismiss_change`, `dismiss_not_found` (POST, login, account-scoped, `back=home`).
- `streaks/views.py`, `templates/streaks/dashboard.html`: the three cards.
- Tests: `inbox/tests/test_change_notices.py`, `streaks/tests/test_views.py` (`ServerNoticeTests`).
- Docs: the inbox and streaks component files, `docs/INDEX.md`.

## Verification
- `uv run python manage.py makemigrations --check`: no changes.
- `DEBUG=1 uv run python manage.py test streaks inbox`: 393 OK (346 before; the rest are the new tests here and tests from another change in progress).
- Ruff check and format on the changed files: clean.

## Not verified
- No browser run: the cards, the Read my chats button and the toast and pop-up still shown by the scripts were not looked at on a real page.
- A real TikTok read (whether names and pictures change between reads the way the tests assume).

## Follow-ups
- "Next up" is still hidden while the "Same person?" card shows (an existing test asserts it).

## Follow-up: two tabs and one read
- `assets/js/autoread.js` checks the shared read record again right before importing, so two tabs that both saw a read end import it once. Only the tab that owes the import clears the record when a read ends. Test: `test_a_read_another_tab_already_imported_is_not_imported_again`.
- The "changed" card skips rows that are not chats, as the "new" card does.
- Known and left alone: a rename found while two rows merge (same TikTok number and handle) is not noticed; a notice that holds both a rename and a picture change is cleared whole when the name changes back; the "more" links open the All chats tab, which shows no notices.
