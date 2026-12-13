# Fast Read now in the warm window
- Date: 2026-12-13
- Type: feat
- Related: ADR-0017 (Kept list and top refresh section), plans/chat-read-speed/T08-fast-read-now.md

## Problem
Read now still read the whole chat list even when the account's hidden window was open and ready, and a new message was only noticed at the next scheduled read or when the owner pressed Read now.

## Approach (and alternatives rejected)
- A new warm window reads the whole list once when it opens and keeps the result in the helper's memory (`WarmWindow.kept`, `laptop/warm.py`). Nothing is posted by the helper. During this read the window is `busy` and `warming`; the next window waits `OPEN_GAP_S` after it ends. A failed opening read closes the window like a failing job.
- `warm.read_job(known, quick, found, say, stats_out)` is the one job for warm reads. A full request is answered from the kept list when it is at most `KEPT_FULL_S` = 120 s old, no job ran since and the list did not change; otherwise the page is read and a full result replaces the kept list. A quick read (T03) never replaces it.
- Read now (`assets/js/autoread.js` `nyroReadNow`) is a quick read when the helper `version` is at least `QUICK_WARM` = 35, `/status` lists this account's window as `ready`, and T03's `wantsQuick()` is true. Otherwise it is a full read as before. Only a full read hides chats; a quick read is imported with `partial: true` from the helper's `stats.partial`.
- Top refresh: a `MutationObserver` (`TOP_WATCH`) counts changes in the first `TOP_ROWS` = 5 rows. While idle the owner thread raises `seq` (at most once per `TOP_SIGNAL_MIN_S` = 30 s, checked once per `TICK_S`), only for the account in use, while the owner is on the site (`ON_SITE_S`) and when `policy.top_refresh` is true. `seq` is in each `POST /warm` entry (0 for `off` entries). `assets/js/warm.js` starts `nyroReadNow({quiet: true})` on a rise for the profile on the page. A quiet read never starts a full read and shows nothing unless the import finds something new.
- `READ_GATE` (`laptop/warm.py`): one lock held by the opening read, each warm read job and the cold read, so the shared `scan.LAST_STATS` is never cleared by another read. The helper answers from a copy of the stats taken inside the gate.
- Logged (fixed words only): "Nyro read in the warm window: quick|full|kept in N s", "Nyro top of the list changed".
- `HELPER_VERSION` is 35. Skew: an older helper keeps Read now full and sends no `seq`; no new route, setting, schema or dependency.
- Rejected: scrolling or a timer for the top refresh, merging quick rows into the kept list, a goto before each read (the stale reload already exists), no gate for the shared stats, posting the opening read from the helper.

## Files touched
- `laptop/warm.py` (`KEPT_FULL_S`, `TOP_SIGNAL_MIN_S`, `TOP_ROWS`, `OPENING_READ_WAIT_S`, `TOP_WATCH`, `TOP_COUNT`, `READ_GATE`, `read_gate`, `read_job`, `WarmWindow` kept/seq/check_top/opening read, `WarmPool._set_top_allowed`), `laptop/helper.py` (`HELPER_VERSION`, `_scan_work`, `_warm_read`)
- `assets/js/autoread.js` (`QUICK_WARM`, `nyroReadNow`, `warmReady`, `save`), `assets/js/warm.js` (`lastSeq`, `watch`)
- Tests: `laptop/test_warm.py` (`KeptListTests` incl. the opening read, `TopSignalTests`), `laptop/test_helper_scan.py`, `inbox/tests/test_browser_page.py` (`TopWatchTests`), `inbox/tests/test_quick_read_page.py`, `inbox/tests/test_warm_beat.py` (`WarmSeqTests`)
- Docs: ADR-0017, `docs/architecture/components/laptop-bot.md`, `docs/architecture/components/inbox.md`, `docs/security/threat-model.md` (T16), `docs/testing/strategy.md`, `docs/INDEX.md`, the plan README and T08 status

## Verification (commands run + results)
- Tests added: see the files above. The docs writer ran no commands; the build and test results belong to the PR.
- Unverified against the real site: whether TikTok updates its top rows in place when a message arrives (the top refresh depends on it), how a `MutationObserver` behaves in an off-screen window, and real timings. A missed change only means the owner presses Read now. Also unverified: if the top rows change every few seconds (relative times, typing marks) the two-equal-checks settle may never end and no top refresh happens (safe: only Read now works); `kept_count` is taken about 300 ms after the scroll to the top, so if TikTok redraws later the kept list may never be reused (safe).

## Follow-ups
- Owner: with a real account, add a message from a phone and watch whether Nyro notices it within about a minute while on the site; tell us what happens.
- T09 (reads and sends for several accounts).
