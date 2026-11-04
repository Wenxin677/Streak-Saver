# Streak button on every chat; activity lines are not chat names
- Date: 2026-11-04
- Type: fix + feature
- Related: [Scan details](2026-11-04-scan-details-same-name-chats.md)

## Problem
1. Some chats were listed under their last message ("You sent a sticker", "You shared a video") or with a blank name. The name read from the row fell back to the first text that was not recognised as the last message, and TikTok's last-message element is not always matched.
2. The Streaks page had no way to say which chat has a streak; the only route was a small text link to the picker, easy to miss.

## Approach (and alternatives rejected)
- Names: `READ_ROWS` (`inbox/adapters/selectors.py`) no longer accepts text that looks like an activity line or repeats the last message, from the name element or the fallback. `laptop/scan.py` `display_name` repeats the check on the helper side, strips invisible characters, and falls back to the @name, then `@<profile link>`, then "Unknown chat". Chat keys are unchanged, so no chat is lost or merged by this. Helper version 6 (Settings offers Update helper). Names already stored are corrected by the next Connect. Rejected: renaming chats by hand (needs a column to survive a re-read; ask first).
- Streak button: every row on the Streaks page has a form button, "Has a streak" or "Not a streak" (`POST /inbox/streak/<pk>/`, `services.mark_streak`, own chats only). A marked chat starts at 1 day or keeps its days and is `streak_manual`; the picker still sets the number. The redirect goes back to the same tab (only `all` / `other` accepted). No JavaScript, no schema change.

## Files touched
`inbox/adapters/selectors.py`, `laptop/scan.py`, `laptop/helper.py`, `inbox/services.py`, `inbox/views.py`, `inbox/urls.py`, `templates/inbox/inbox.html`, `assets/css/app.css`, tests, docs.

## Verification (commands run + results)
- See the hand-off message for the test run.
- Not verified: the real TikTok page. If a chat still shows a wrong name after Update helper and Connect, the name sits in an element the script does not reach; send the row's HTML.

## Follow-ups
- Rename a chat by hand if the scan cannot find its name (needs a column).
