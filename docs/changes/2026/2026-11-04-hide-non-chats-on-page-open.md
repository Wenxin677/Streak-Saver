# Hide stored non-chat rows when the page opens
- Date: 2026-11-04
- Type: fix
- Related: [Leave out rows that are not chats](2026-11-04-leave-out-non-chat-rows.md)

## Problem
Rows like "You shared a video" stored by an earlier read stayed on the Streaks page (All chats tab) until the next chat read, because they were only hidden during an import.

## Approach (and alternatives rejected)
- `services.hide_non_chats(account)` sets such stored rows `removed` (hidden, not deleted). It runs when the Streaks page and the picker open, and at the end of every import (replacing the inline version).
- Rejected: a data migration; the page-open check is cheap (one account's chats) and needs no schema step.

## Files touched
`inbox/services.py`, `inbox/views.py`, `inbox/tests/test_remove_new.py`, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test inbox laptop.test_scan`: 148 OK; ruff clean.
- Not verified against the live site.
