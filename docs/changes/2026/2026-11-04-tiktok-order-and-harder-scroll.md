# Chats in TikTok's order, and a harder scroll for long lists
- Date: 2026-11-04
- Type: feat
- Related: [all chats, remove, new alert](2026-11-04-all-chats-remove-new-alert.md)

## Problem
The owner's streak chats are mostly near the top of the TikTok inbox, but the picker listed chats A to Z, so they were scattered. The owner also saw only 78 chats and has more.

## Approach (and alternatives rejected)
- `Conversation.position` (migration 0008) holds the chat's place in the last read (0 is the top; a chat never read sorts last). `_store` sets it from the scan order, which is the page's top-to-bottom order. The picker lists by position; the model's default order is now streak days, then position, so the No streak and All chats tabs follow TikTok's order. Rejected: guessing the order from last-message time (the page gives none).
- The scan now also scrolls with the mouse wheel over the list (some lists only load more on a real wheel event), waits 1.5 s per round and gives up after 8 rounds with nothing new (was 5 rounds of 1 s). A Chromium test uses a list that loads 40 chats per scroll up to 230 and checks all 230 come back in order.

## Files touched
`inbox/models.py`, `inbox/migrations/0008_conversation_position.py`, `inbox/services.py`, `inbox/views.py`, `laptop/scan.py`, tests, docs.

## Verification (commands run + results)
- ruff clean, `makemigrations --check` clean; inbox tests and `laptop.test_scan`: 79 and 6 OK (new: order tests, lazy-list scan).
- Not verified: the real TikTok page. The cause of the 78-chat stop is still a guess.

## Follow-ups
- If Connect still stops at 78 after updating the helper, the page may load chats another way (a button, or a different scroll box); needs a look at the real page's structure.
