# Quick read compare check
- Date: 2026-12-12
- Type: feat
- Related: ADR-0016, ADR-0015, plans/chat-read-speed/T04-compare-check.md

## Problem
Nothing told the owner whether the quick read's stop rule would miss a new, renamed or moved streak chat.

## Approach (and alternatives rejected)
- After a full read given `known`, the helper sets `stats.quick_stop_at` (`scan.quick_stop_at`: where `quick_verdict` would have stopped, or `null`).
- Every full read now sends `known` (Connect, Read chats, Read now, full on-open reads) to a helper of version 30 or newer.
- The page posts `compare_at`; `POST /inbox/import/` replies `quick_miss`, the streak chats from there down that a quick read would have missed. Ignored on a partial read or an invalid value. What is stored does not change.
- The page keeps the result in `localStorage` `nyroQuickCheck<account>`; Settings shows "Quick read check, last full read N ago: ..." next to the read times.
- `HELPER_VERSION` is 31.
- Rejected: counting in the helper, copying the stop rule into the server, an automatic fallback. Declined (owner decision): `TikTokAccount.quick_missed` / `quick_checked_at` and migration `inbox/0012`.

## Files touched
- `laptop/scan.py` (`quick_stop_at`, `read_chats`), `laptop/helper.py` (`_scan_work`, `HELPER_VERSION`)
- `inbox/services.py` (`import_chats`, `_store`), `inbox/views.py` (`import_chat_list`), `templates/inbox/connection.html` (`data-plan`, `#quick-check`)
- `assets/js/laptop.js` (`scanBody`, `sendChats`, `showQuickCheck`), `assets/js/autoread.js` (`begin`, `save`)
- Tests: `laptop/test_scan.py`, `laptop/test_helper_scan.py`, `inbox/tests/test_quick_check.py` (new), `inbox/tests/test_import.py`, `inbox/tests/test_read_times.py`, `inbox/tests/test_quick_read_page.py`
- Docs: ADR-0016, `docs/architecture/components/laptop-bot.md`, `docs/architecture/components/inbox.md`, `docs/testing/strategy.md`, `docs/INDEX.md`, the plan README and T04 status

## Verification (commands run + results)
- Tests added: see the files above. The docs writer ran no commands; the build and test results belong to the PR.
- Unverified against the real site: no read has run on TikTok; whether the count is ever non-zero is unknown.

## Follow-ups
- T05 (warm window).
- If the owner wants the count in every browser, the declined schema option in ADR-0016.
