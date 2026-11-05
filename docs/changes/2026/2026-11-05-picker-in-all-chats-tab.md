# Pick streaks on the All chats tab
- Date: 2026-11-05
- Type: feat
- Related: PR #44 (tile grid picker)

## Problem
Picking which chats have a streak meant leaving the Streaks page for a separate page that was reached from Settings. The owner wants everything on the Streaks page.

## Approach (and alternatives rejected)
- The tile grid picker is a partial (`inbox/_picker.html`) shown on the All chats tab in place of the row list. Streaks and No streak tabs are unchanged.
- The picker form still posts to `inbox:edit`, which saves with `services.set_streaks` and redirects to the All chats tab. A GET of the old address redirects to the tab and keeps the read numbers, so the Connect page's link still works.
- The "Last read" note moved to the tab. Links on the Streaks page and the Settings "Pick streaks" button point to the tab.
- Tile order on the tab is the tab's own order (streaks first, then TikTok's order).
- Rejected: moving the save into the Streaks view (more churn, same result).

## Files touched
`inbox/views.py`, `templates/inbox/_picker.html` (new), `templates/inbox/inbox.html`, `templates/inbox/edit.html`, `templates/inbox/connection.html`, `inbox/tests/*`, docs.

## Verification (commands run + results)
- See the PR for the full test run, `ruff check .` and `ruff format --check .`.
- Not tried in a browser against the live site.
