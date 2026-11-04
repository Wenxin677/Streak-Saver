# Faster tab switching
- Date: 2026-11-04
- Type: fix (performance)
- Related: none

## Problem
Switching between Dashboard, Streaks and Settings was slow. Every page calls `streaks.services.pending()`, which ran two queries per streak chat (an `exists()` and a `count()` on today's sends). With 40 streak chats a tab ran about 90 queries; on Render with a remote Postgres each one is a network round trip.

## Approach (and alternatives rejected)
- `pending()` reads the chats once and today's sends for all of them in one query, then applies the same rules in Python (one good send today, or `MAX_TRIES` failures, leaves a chat out). Two queries, whatever the number of chats.
- Rejected: an `annotate(Count(..., filter=...))` query; it is harder to read for no measurable gain at this size.

## Files touched
`streaks/services.py`, `streaks/tests/test_services.py`, docs.

## Verification (commands run + results)
- Local measure, 60 chats (40 with a streak), SQLite: Dashboard 95 -> 16 queries, Streaks 96 -> 17, Settings 89 -> 10.
- New test `test_query_count_does_not_grow_with_the_number_of_chats` fails on the old code (41 queries) and passes now (2).
- `DEBUG=1 uv run python manage.py test`: OK; `ruff check .` clean.
- Not measured against the live site.
