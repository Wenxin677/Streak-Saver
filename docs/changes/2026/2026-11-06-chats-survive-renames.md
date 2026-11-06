# Chats survive a new name, @name or picture
- Date: 2026-11-06
- Type: feat
- Related: [inbox](../../architecture/components/inbox.md), [laptop bot](../../architecture/components/laptop-bot.md)

## Problem
A chat was found again by its profile link, else its @name, else its display name. A contact who changed their @name, or whose chat had no link and who changed their name, looked like a new chat: the old row lost its streak count (unless typed by hand) and a duplicate appeared.

## Approach (and alternatives rejected)
1. **TikTok's permanent number.** `Conversation.tiktok_id` (new, migration 0009). The scan listens to the JSON answers the Messages page loads (`laptop/scan.py`, `IdCollector`) and pairs every `unique_id`/`uniqueId` with a `uid`/`user_id`/`userId` of 5-25 digits. Each chat sent to the site carries `uid` when its link or @name is in that map. `services._store` matches a read chat by number first, then by handle, so a renamed chat is the same row with its streak, history and flags. A row stored before numbers existed gets its number on the next read. A handle whose stored chat has a different number belongs to someone else now: the old row gives it up (`handle~pk`). A person stored twice (before numbers) is merged (`services.merge_chats`).
2. **Rename question, for chats with no number.** When a read finds a chat first seen now, and exactly one older chat that went missing shares its picture file (TikTok's size/format/expiry suffix ignored) or its last message, and no other new chat claims that older chat, the Streaks page asks "Is X the same chat as Y?" with Yes, keep the streak (`confirm_rename`: the older chat takes the new name and handle, keeps streak and send history) and Not the same (`dismiss_rename`: not asked again, since only chats first seen in a read are matched). Chats with two different numbers are never suggested. Nothing is merged without the owner.
3. **Shape file.** With `NYRO_SHAPE_FILE=<path>` set when the helper runs, a scan also writes the key names and value kinds (never the values) of every TikTok JSON answer, mode 0600, so the key guesses in (1) can be fixed from the real page.
- The last-read line shows how many chats got a number ("N with a TikTok number"). Helper version 18.
- Rejected: merging automatically on a picture or message match (a wrong match would hand one person's streak to another); keying on the picture (changes with the picture).

## Files touched
`inbox/models.py`, `inbox/migrations/0009_conversation_tiktok_id_rename_of.py`, `inbox/services.py`, `inbox/views.py`, `inbox/urls.py`, `inbox/adapters/base.py`, `templates/inbox/inbox.html`, `templates/inbox/edit.html`, `laptop/scan.py`, `laptop/helper.py`, `assets/js/laptop.js`, tests `inbox/tests/test_rename.py`, `laptop/test_scan.py`.

## Verification
`uv run ruff check .`, `uv run ruff format --check .`, `uv run python manage.py makemigrations --check --dry-run`, `uv run python manage.py test`: all pass (463 tests; 436 before).

## Not verified
- The key names (`unique_id`, `uid`, ...) are guesses; no TikTok account was available. Until a real read shows a count above 0 in "with a TikTok number", only the rename question (2) protects a renamed chat. Run Connect with `NYRO_SHAPE_FILE` set and share the file to settle it.

## Follow-ups
- Fix `NAME_KEYS`/`UID_KEYS` in `laptop/scan.py` from the shape file.
