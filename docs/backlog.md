# Backlog

| Item | Trigger |
|---|---|
| Message history per chat (read bodies, not only the last line) | A need to react to what a contact wrote |
| Several send times a day or per-chat messages | A streak needs more than one message |
| Sticker choice (not just the first one) | Owner wants a specific sticker |
| Measure Chromium's memory on a 512 MB instance; trim flags | First out-of-memory kill, or the first real deploy |
| Log in to TikTok from the site through a remote browser (the owner types the password in a streamed browser) | The cookie paste proves too fiddly or TikTok rejects pasted cookies, and a host with enough memory exists |
| Check `MESSAGE_ITEM`, `CHAT_LIST` and `CHAT_PROFILE_LINK` in `selectors.py` against the live page | The first real check and send (`manage.py tiktok_snapshot`) |
| A virtualized chat list (rows removed as they scroll away) | Chats missing below the first screen after a real check |
| Chats beyond `MAX_CHATS` (200) lose their streak count after a check | An account with more than 200 chats |
| The send settings form says "Pick an emoji." for any invalid field, also a bad time zone | Next change to `streaks/views.py` |
| Khmer translation and a Get started checklist (as in the sister project) | After this batch is merged: both touch most templates |
| A crash or restart mid-check leaves its lock held for 10 to 30 minutes, with no way to clear it | The next "already running" report with no job actually running (then a "Clear stuck run" action or a renewed lock) |
| Detect group chats from the page instead of by hand | The first real check shows what a group row looks like (`manage.py tiktok_snapshot`) |
| Grow a typed streak by one for each day a send goes through (it goes stale now) | The owner reports numbers drifting from TikTok's |
| Auto-reply page and a schedule form (UI removed 2026-11-04; `Schedule`, `streak_run`, the cron endpoint and `SCHEDULE_ENABLED` are kept) | The owner starts the auto-reply feature |
