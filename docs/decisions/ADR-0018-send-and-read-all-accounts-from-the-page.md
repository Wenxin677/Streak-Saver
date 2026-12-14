# ADR-0018: Send and read all accounts from the page, one at a time
- Status: accepted; the "One after the other only" rule is superseded for sends by [ADR-0019](ADR-0019-send-two-accounts-together.md) (Read all stays one after the other)
- Date: 2026-12-13
- Relates to: [ADR-0017](ADR-0017-warm-window-owner-thread.md), [ADR-0005](ADR-0005-local-laptop-helper.md); plan [T09](../plans/chat-read-speed/T09-all-accounts-send-read.md)

Unverified against the real site: several real accounts sent from one laptop in a row, TikTok's reaction to that, a real helper run, and the layout on real laptops. Everything below is tested only with fakes.

## Context
The owner can link up to five TikTok accounts but had to switch to each one and press Send now or Read now by hand. Each action already works for one account through the helper (`POST /run`, `POST /scan` with `profile`). The helper allows one run at a time (409 otherwise).

## Decision
- **The page drives the list, one helper call at a time.** `assets/js/run-all.js` takes the ticked accounts and, for each, calls `window.nyroSendFor` (`send-all.js`) or `window.nyroReadFor` (`autoread.js`), waits `ACCOUNT_GAP_MS` = 5000, and goes on. Why: the helper keeps "one run, one account" and its tested 409 rule; it holds no list that could be lost on a restart or an update; only the page can post the send log and the import (CSRF, `account` in the body), so a page must be there between accounts anyway. Cost: closing the tab stops the list after the current account.
- **One after the other only.** (Superseded for sends by [ADR-0019](ADR-0019-send-two-accounts-together.md), 2026-12-14.) When written, no "run together" switch existed; the owner left it out until tested with accounts they can afford to lose. Order: the order the page shows, which is by `pk`.
- **Pause on `signin` or `check`; resume by hand only.** A run that ends with kind `signin` or `check` pauses the list: nothing more starts, the row says why, and Resume restarts from that account. Any other error pauses too (row text "did not finish"). Nothing ever resumes by itself, so no send happens as a surprise. A "Stop all" calls `POST /stop` and ends the list.
- **A busy helper is retried, then pauses.** A 409 gives kind `busy`; `run-all.js` waits `BUSY_WAIT_MS` = 10 s and tries the same account again, at most `BUSY_RETRIES` = 3 times, then pauses.
- **The list is saved in `localStorage` key `nyroRunAll` for 12 hours** (`{kind, queue, index, paused, savedAt}`). After a reload an unfinished record shows a Resume button and a "Not finished" line; it never starts. A record older than 12 hours, or one that does not pass the shape check, is dropped.
- **Inline switch with a reload fallback.** `POST /inbox/accounts/<pk>/switch/` with `HX-Request` and `inline=1` answers 200 with an `HX-Trigger` event `nyro:account` and no message. `assets/js/account-switch.js` writes the account into `#autoread`, fires `nyro:account-changed`, and re-fetches `#main` (`window.streakNav.fetchPage` / `swapMain`). Any failure (bad event, no `htmx` or `streakNav`, fetch error, page without `#main`) calls `location.reload()`, which is what the switch did before. The scripts read the account from `#autoread` each time they act, not once at load. A switch during a list does not stop it. The profile card keeps its reload switch.
- **Helper additions (small, additive; version 36).** `GET /status` has `busy`: `{"kind": "send" | "read", "profile": key}` or `null`. `GET /scan` and `GET /result` carry `problem_kind`: `"signin"` (`scan.SignInNeeded`), `"check"` (`scan.ChatsNotShown`) or `""`. `SignInNeeded` already existed in `laptop/scan.py`; the send path (`sender.send_on_page`) now raises it for a signed-out background window, and `wait_for_chats` raises the new `ChatsNotShown`. Both are `ScanError` subclasses with the old texts, so existing catches are unchanged.
- **Skew rule with an older helper.** The site works with a helper below version 36. With no `busy` key, a row shows only "Nyro is busy" when `running` or `scanning` is true, and Send now of any account is held while the helper is busy. With no `problem_kind` (the key is missing from the answer), any problem text counts as `check`, so a failed run still pauses the list (safe side). A new helper with an older site just adds keys the old page ignores.
- **Send list per account at run time.** `GET /streaks/send-list/<pk>/` (`streaks.views.send_list`) gives that account's handles when its turn comes, so they are fresh. It is login only, own accounts only (404 otherwise), read-only and never cached.
- **Controls.** The list controls ("Send all to" checkboxes, Send all, Read all, Resume) are drawn when the owner has 2 or more accounts and hidden by CSS (`.run-all:not(:has(.run-pick-item + .run-pick-item))`) and by `run-all.js` (`box.hidden = boxes.length < 2`) when fewer than 2 linked accounts have a checkbox. The Accounts box and the Streaks page account tabs are drawn with 2 or more accounts.

## Alternatives considered
- **A queue in the helper.** Rejected: list state lost on restart or update, a second place for the 409 and stop rules, and the page is needed for the send log anyway.
- **A "run together" switch.** Left out on purpose at the time (owner decision); built for sends on 2026-12-14, see [ADR-0019](ADR-0019-send-two-accounts-together.md).
- **Resume by itself after a pause or reload.** Rejected: a surprise send, and a sign-in or captcha needs the owner.
- **Reload on every switch (the profile card's way).** Kept only as the fallback; it flashes the page and drops script state.
- **Fresh send list from the page at load.** Rejected: stale by the time the account's turn comes.

## Consequences
- Good: the helper's rules and tests are untouched; a bad account stops the list instead of the whole laptop; no schema, CI or dependency change.
- Bad: the tab must stay open for a list to go on; each account still pays its own run time (a warm window, [ADR-0017](ADR-0017-warm-window-owner-thread.md), is used when ready); a busy helper costs up to 30 s of waiting before a pause.
- A `problem_kind` of `check` can mean a captcha or a slow list; Nyro cannot tell (no captcha detection). Unverified against the real site.
- Not tested without real accounts: the 5 s gap and the three-account run against TikTok, rate limits, captcha, and the layout on real laptops.
