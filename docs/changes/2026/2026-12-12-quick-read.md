# Quick read on site open
- Date: 2026-12-12
- Type: feat
- Related: ADR-0015, ADR-0014, plans/chat-read-speed/T03-quick-read.md

## Problem
The automatic read on site open scrolled the whole chat list, though usually only the top changed.

## Approach (and alternatives rejected)
- New `GET /inbox/read-plan/?account=<pk>` returns the stored top 50 chats and every streak handle, or `{"plan": null}`.
- The page adds `known` and `quick: true` to `POST /scan` for the on-open read only. The helper stops once 10 chats in a row match the stored ones and every streak chat was read, then posts `partial: true` (ADR-0014).
- Oddities (`unreadable`, `far_off`, `top_missing`) turn the read into a full read in the same window.
- Schedule in `localStorage`: quick only after a full read of this account earlier today (under 3 days old) and with helper version 30 or newer. Connect, Read chats and Read now are full.
- `/scan` takes a body up to 128 KB; `/run` stays at 32 KB. `HELPER_VERSION` is 30.
- Rejected: the helper calling the site, a new helper endpoint, a schedule stored on the account, a second window for the fallback (see ADR-0015).

## Files touched
- `laptop/scan.py` (`clean_known`, `quick_verdict`, `read_chats`, `scan`, `_scan_once`), `laptop/helper.py` (`MAX_SCAN_BODY`, `_start_scan`, `_scan_work`, `real_scanner`, stats copy, `HELPER_VERSION`)
- `inbox/services.py` (`quick_read_plan`), `inbox/views.py` (`read_plan`), `inbox/urls.py`, `templates/base.html` (`data-plan`)
- `assets/js/autoread.js`, `assets/js/laptop.js`
- Tests: `laptop/test_scan.py`, `laptop/test_helper_scan.py`, `inbox/tests/test_read_plan.py` (new), `inbox/tests/test_quick_read_page.py` (new), `inbox/tests/test_autoread_progress.py`
- Docs: ADR-0015, `docs/architecture/components/laptop-bot.md`, `docs/architecture/components/inbox.md`, `docs/testing/strategy.md`, `docs/security/threat-model.md`, `docs/INDEX.md`, the plan README and T03 status

## Verification (commands run + results)
- Tests added: see the files above. The docs writer ran no commands; the build and test results belong to the PR.
- Unverified against the real site: no quick read has run on TikTok; the stop rule is a guess about how TikTok orders chats.

## Follow-ups
- T04 adds the compare check that records what a quick read would have missed.
- The security review of the `/scan` body change and the read-plan endpoint.
