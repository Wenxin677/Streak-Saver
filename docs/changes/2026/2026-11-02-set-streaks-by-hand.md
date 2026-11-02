# Set streaks by hand, grey flame while a reply is owed, group tag
- Date: 2026-11-02
- Type: feat
- Related: docs/architecture/components/inbox.md, docs/architecture/components/laptop-bot.md

## Problem
TikTok's web Messages page does not show streaks, so every check read 0 days and nothing was ever sent. The owner also wants to see which chats are groups and which are waiting for a reply (the other side sent a video and the owner has not answered, so the flame is not lit).

## Approach (and alternatives rejected)
- New page `inbox:edit` ("Set streaks by hand"): every chat from the last check with a days box, a Group box and a "They sent a video, I haven't replied" box. Saving sets `streak_days`, `streak_manual`, `is_group`, `awaiting_reply` (`services.set_streaks`). Streak chats then show in the Streaks tab and are sent to by the normal daily rules.
- `streak_manual` stops a check from erasing a typed streak: a check without a badge keeps it, a badge TikTok does show replaces it, and a typed streak is not zeroed when the chat is missing from a check.
- `awaiting_reply` is set by hand, or by a check when the chat is unread and its last-message line mentions a video (`streak.looks_like_video`, a guess from text). A successful send (sticker or emoji) clears it; a later check never clears it. The flame is grey (`.flame.dim`) while it is set and lit otherwise.
- `is_group` is set by hand only. Rejected: detecting groups from the page, because the live page has not been checked (backlog).
- Rejected: counting the streak up each day automatically. The typed number goes stale until the owner edits it (backlog).
- Schema: three boolean columns with defaults (migration `inbox/0003`), no data change.

## Files touched
`inbox/models.py`, `inbox/migrations/0003_*`, `inbox/services.py`, `inbox/streak.py`, `inbox/views.py`, `inbox/urls.py`, `streaks/services.py`, `templates/inbox/inbox.html`, `templates/inbox/edit.html`, `templates/streaks/dashboard.html`, `assets/css/app.css`, `inbox/tests/test_manual_streaks.py`.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox.tests.test_manual_streaks laptop`: 36 tests, OK.
- `DEBUG=1 uv run python manage.py test`: 239 tests, OK. `ruff check`, `ruff format --check`, `makemigrations --check`: pass.
- Not verified: the real TikTok (video preview text, unread flag), and how the grey flame looks in each browser (CSS `filter` on the emoji).

## Follow-ups
See backlog: detect group chats, grow a typed streak by one a day.
