# Reuse the Messages page between sends
- Date: 2026-10-31
- Type: perf
- Related: 2026-10-31-send-now.md
## Problem
`BrowserConnector.send()` called `_messages_page()`, which did a full `page.goto` of the Messages URL and waited for the chat list on every call. With many streak chats a run spent most of its time reloading TikTok, so a Send now run could pass its 10-minute limit and used more memory.
## Approach (and alternatives rejected)
- `_messages_page()` returns the current page without navigating when `page.url` starts with `https://www.tiktok.com/messages` and a chat row is present. Otherwise it navigates exactly as before, with the same error handling and texts.
- A new connector's page is `about:blank`, so its first call always navigates and a check still reads a fresh inbox.
- Rejected: a flag recording "already loaded" (goes stale when the page navigates away); checking the URL alone (a Messages page with no chat list would be reused).
## Files touched
`inbox/adapters/browser.py` (body of `_messages_page` only), `inbox/tests/test_browser_reuse.py`, this doc.
## Verification (commands run + results)
- See the PR body for the commands and results.
- Not verified: the real TikTok page, which needs a real account.
## Follow-ups
None.
## Docs to update after merge
- `docs/architecture/**`: note that the browser connector reuses the open Messages page when it still shows the chat list, and reloads otherwise.
- `docs/backlog.md`: close the item about reloading Messages for every send, if present.
- `docs/security/**`, `.env.example`, `README.md`: no change; no new env vars or threats.
