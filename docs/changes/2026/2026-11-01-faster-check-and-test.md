# Faster Check inbox and Test connection
- Date: 2026-11-01
- Type: perf
- Related: inbox/adapters/browser.py

## Problem
Both buttons run one headless-Chromium inbox read. It slept a fixed 800 ms after every scroll of the chat list and loaded images, fonts and media it never uses.

## Approach
- `_load_all_rows` waits for the row count to grow (`wait_for_function`, at most `LIST_WAIT_MS` = 1 s) instead of sleeping 800 ms. New rows are seen at once; the stop rule is unchanged (2 rounds without growth), so no chat is missed more easily.
- A context route blocks `media` and `font` always, and `image` only while `inbox()` or `probe()` run (`_checking`). `send()` loads images, since the sticker panel is made of them. The streak badge script reads `alt`, which stays in the page.
- Rejected: stopping after one stalled round (a slow lazy load would drop a chat and zero its streak).

## Files touched
- `inbox/adapters/browser.py`, `inbox/tests/test_browser_page.py`

## Verification
- `uv run ruff check .`, `ruff format --check .`: pass. `manage.py test inbox`: 92 pass.
- Not verified: the real speed-up and that TikTok still renders the list with images blocked (needs a real account). If a check then says the inbox didn't load, remove `"image"` from `_BLOCKED_WHILE_CHECKING`.
