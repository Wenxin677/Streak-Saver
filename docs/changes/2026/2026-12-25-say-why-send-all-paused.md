# Say why Send all paused
- Date: 2026-12-25
- Type: fix
- Related: ../../decisions/ADR-0019-send-two-accounts-together.md

## Problem
When a send failed during Send all, the page only said "<account> did not finish". With two accounts sending together there is no toast, so the reason Nyro reported was lost and the failure could not be diagnosed.

## Approach (and alternatives rejected)
- `send-all.js` returns the reason (`why`) with a failed result; `run-all.js` adds it to the pause message. Text only (`textContent`).
- Rejected: changing how the laptop helper sends before the real error is known.

## Files touched
- `assets/js/send-all.js`, `assets/js/run-all.js`, `streaks/tests/test_run_all_browser.py`

## Verification
- `manage.py test streaks`: 239 passed; `ruff check` and `ruff format --check` passed.
- Not verified: a real send on the owner's laptop.

## Follow-ups
- The cause of the owner's repeated failure is still unknown. Read the reason in the pause message, or `helper.log` on the laptop.
