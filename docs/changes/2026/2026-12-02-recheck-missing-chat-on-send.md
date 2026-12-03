# Send now looks again for a chat it could not find
- Date: 2026-12-02
- Type: fix
- Related: [laptop bot](../../architecture/components/laptop-bot.md), [send misses fewer chats](2026-11-05-send-misses-fewer-chats.md)

## Problem
When Send now did not find a streak chat, it reported the chat as "Chat not found" after one sweep of the inbox (two when something else was sent). TikTok's list can be stale or half drawn, so a chat that was there could be given up on.

## Fix (helper version 25)
`send_loop` in `laptop/sender.py` takes an optional `reload` callable. When the passes are over and chats are still missing (never met in a sweep that reached the end of the list), there is no problem and no stop, it calls `reload()` and runs one more full sweep from the top with fresh state, looking only for those chats. Found chats are sent to and leave `failed` and `missing`; the others stay in both, as before. A stop or problem during the re-check reports no chat as missing (they are only failed). If the reload itself fails, the chats stay missing.
`send_chats` passes a closure that goes to TikTok's Messages page again (`domcontentloaded`, 45 s) and waits for the chat rows. The result shape is unchanged.

## Cost
A chat that is truly gone now costs one more sweep and one page reload: two sweeps when nothing else was sent, three when something was.

## Verification
- `laptop.test_sender`: new tests for found on re-check, still missing, a failing reload, no reload after a stop or problem, no reload when nothing is missing, a stop during the re-check, and the closure from `send_chats`. Sweep-count tests changed: "never found costs one sweep" is now two, "at most two sweeps when others are sent" is now three, the missing-chat count is now three, and the missing-with-flaky-retry count is now three.
- Real Chromium against a test page. Not verified: the real TikTok site.
