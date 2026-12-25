# Say why a send try failed, and never send twice
- Date: 2026-12-25
- Type: fix
- Related: 2026-12-25-say-why-send-all-paused.md, ../../decisions/ADR-0020-never-send-a-chat-twice.md

## Problem
The laptop helper caught every failed send try and dropped the error, so after five in a row the owner only saw "Stopped after 5 tries in a row failed.". The owner also confirmed that messages reported as failed did arrive, so retries sent duplicates.

## Approach (and alternatives rejected)
- Each failed try gets a short fixed reason, printed to `helper.log`; the stop message adds the last one. No chat names, handles, page text or exception messages.
- "The message box did not open." now means only that the box never showed. Failing to type in it and text left in it have their own words.
- Once a send may have happened, the chat is not retried and gets no fallback (ADR-0020). An unconfirmed send is logged with a names-free line.
- `HELPER_VERSION` is 38, so installed helpers can update to this fix.
- A flame left in the box by an earlier try is sent as it is, not typed again.
- Rejected: logging the raw exception (it can hold page text).
- Retry counts, waits and selectors are unchanged.

## Trade-off
A send TikTok silently refused shows as sent. `MESSAGE_ITEM`, used to confirm a send, is unverified against TikTok.

## Files touched
- `laptop/sender.py`, `laptop/test_sender.py`, `laptop/helper.py` (`HELPER_VERSION` 38), `docs/architecture/components/streaks.md`

## Verification
- `manage.py test`: 1276 tests; the only 2 failures were the version-number checks, updated to 38 and rerun. After the review fixes: `test_sender` 81, `test_helper`, `test_helper_scan` and `test_updater` 243, all passed; `ruff check` and `ruff format --check` passed.
- Not verified: a real send on the owner's laptop.

## Follow-ups
- Installed helpers take this (version 38) once it is deployed and the owner updates Nyro.
- Why a delivered message is not counted on TikTok is still unknown. Read `helper.log` on the laptop.
