# Stop listing streaks that ended
- Date: 2026-10-31
- Type: fix
- Related: none
## Problem
`inbox.services._store` updated only the chats the latest check returned. A chat seen with a streak and missing from the next check kept its old `streak_days` forever, so the Streaks page kept listing it as "Not sent today".
## Approach (and alternatives rejected)
- After storing a non-empty check, one `.update(streak_days=0)` on this account's chats that have a streak and whose handle is not in the check. `seen_at` is left as it was.
- An empty check (zero chats) changes nothing, as a guard against a page that loaded without rows.
- Views and templates are unchanged; the home page is fixed by the data.
- Rejected: filtering in the view (the stale data would stay wrong for every other reader).
## Files touched
`inbox/services.py` (`_store` only), `inbox/tests/test_stale_streaks.py` (new), this doc.
## Verification (commands run + results)
See the pull request Verification section.
## Follow-ups
- Chats beyond `MAX_CHATS` (200) in a check would be zeroed. Streak chats are recent, so they sit near the top and should be inside the limit.
## Docs to update after merge
- `docs/backlog.md`: note the `MAX_CHATS` follow-up above.
- No new env vars, threat-model rows or architecture changes.
