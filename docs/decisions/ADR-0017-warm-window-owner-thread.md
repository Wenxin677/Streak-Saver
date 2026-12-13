# ADR-0017: Warm TikTok window and its owner thread
- Status: accepted
- Date: 2026-12-12
- Last updated: 2026-12-13 (Several windows section, T07)
- Relates to: [ADR-0005](ADR-0005-local-laptop-helper.md), [ADR-0015](ADR-0015-quick-read-on-site-open.md); plan [T05](../plans/chat-read-speed/T05-warm-window.md)

## Context
Every read and every send launched a new TikTok browser window, loaded the Messages page and waited for chat rows, then closed it. That start-up cost is paid on each Read now, each on-open read and each Send now. Keeping one window open for the active account, hidden, skips it. The helper's browser code uses Playwright's sync API, which must be used from the thread that started it, and the helper runs each read or send on its own short-lived thread, so a window could not simply be kept and reused.

## Decision
- **One hidden window per wanted account.** `laptop/warm.py` `WarmPool` keeps a `WarmWindow` per profile in `_windows`. T05 kept at most one (the profile of the last heartbeat); since T07 it keeps up to `MAX_WARM_WINDOWS` = 3, see "Several windows" below.
- **One owner thread per window.** Each `WarmWindow` runs in its own daemon thread (`nyro-warm`) that starts `sync_playwright()`, launches the profile with `background=True`, attaches an `scan.IdCollector`, loads the Messages page and waits for chat rows (`OPEN_WAIT_S` = 60). Other threads hand it work through `WarmWindow.run(job, should_stop, timeout)`, a `queue.Queue`; the owner thread runs one job at a time and returns the result or re-raises the error. Closing, reloading and the health check happen on that thread too.
- **The helper owns the idle clock.** `WarmPool.tick()` (every `TICK_S` = 5 s, a daemon thread started by `start()`) closes a ready window with no heartbeat for `IDLE_PLUGGED_S` = 600 s, and asks for a reload of a page loaded over `STALE_S` = 900 s ago (done between jobs; a job that finds the page stale reloads first). A window never closes or reloads during a job: a close asked while busy happens right after the job.
- **The site only sends heartbeats.** `assets/js/warm.js` posts `POST /warm` every 30 s, only while `document.visibilityState` is `visible` and `document.hasFocus()`, plus one at once on returning to the tab or window focus (at most one per 10 s). It runs only when the account is linked, a helper token is saved, the Settings switch is not off, and the first `GET /status` said `can_warm: true`. A 404 or 403 from `/warm` stops it for that page; network errors are silent.
- **Helper routes** (`HelperCore._warm`): `POST /warm` (heartbeat; answers `{"warm": [{"profile", "state", "problem"}]}`) and `POST /warm/close` (optional `profile`, none closes all; 202 `{"closing": n}`). Body capped at `WARM_MAX_BODY` = 1024 bytes (over it: 413, unread), a JSON object, `profile` checked by `clean_profile`, unknown keys ignored, 409 while updating, 404 when there is no pool or no Playwright. `GET /status` gains `can_warm` and `warm`. Same token, Origin and Host checks as every route.
- **The pool never opens a window while a run is going** (`HelperCore.busy`: a read, a send or an update). A heartbeat during a run only refreshes the clock; a later heartbeat opens the window.
- **Any warm failure falls back to the cold path.** Before a job's real work starts the owner thread checks the page (open, address still on the Messages page, signed in, at least one chat row). A failure, a window not ready in time, or a closed window closes it and raises `warm.WarmUnavailable`; `HelperCore._warm_read` and `_warm_send` then return `None` and the existing `scan_chats` / `send_chats` run as before, so sign-out messages and the `login` phase are unchanged. A window with a problem (`signin` or `check`) stays listed as `off` and is not reopened until a cold read or send of that profile succeeds (`clear_problem`). If a window is closing and does not finish within `CLOSE_WAIT_S` = 20 s the run fails with "Nyro is closing the TikTok window. Try again in a minute."
- **Connect never uses the warm window.** A non-background read (Connect) closes that profile's window, waits for the close, then launches as before. Quit and Update close every window first (`close_all`).
- **Settings switch "Keep TikTok ready"** (`#warm-toggle`), default on, stored in this browser's `localStorage` key `nyroWarm` (`off` disables). Turning it off sends `POST /warm/close`.
- `HELPER_VERSION` was 32 for T05 (33 since the Power section below). Skew: an older helper has no `can_warm`, so the page never beats; an older site never sends a heartbeat, so no window opens.

## The concurrency-model change
Until now the helper had no long-lived browser: each read or send launched Playwright on its own thread and closed it at the end, and the helper's one-run-at-a-time lock was the only coordination. Now there is a second kind of thread that holds a browser open between runs. Rules that keep it safe: only the owner thread touches the page; callers wait on events, never touch Playwright; the pool lock covers only bookkeeping; a profile folder is used by at most one browser at a time (no window opens while a run is going, and the cold path runs only after `WarmUnavailable`, which means no window for that profile is open, opening or closing).

**A cold run and a warm window never share a profile folder.** Every run sets its running flag (`_running`, scan `running` or `_updating`) under the helper lock before it touches the pool. `WarmPool.tick()` holds the pool lock from its busy check until the new window is registered and started. A run that starts just after the busy check waits on the pool lock in `run_in`, `close` or `wait_closed`, then sees that window and uses or closes it; a run that starts before the check makes `is_busy()` true, so nothing opens. `run_in` raises `WarmUnavailable` only when no window for that profile is left. Lock order is pool lock, then helper lock; the helper never calls the pool while holding its own lock. Quit sets no running flag, so it relies on the pool's shut flag set by `close_all` (a failed update calls `resume()`). Covered by `test_a_run_that_starts_after_the_busy_check_still_finds_the_window`.

## Other behaviour
- The idle clock also applies to a window that is still opening.
- A close asked while a window is opening is not a failure (no problem is recorded).
- The first problem of a window is kept (a later one does not replace it); a sign-in found by the stale reload stays a sign-in.
- At most 8 problems are remembered (`MAX_PROBLEMS`; the oldest is dropped).
- `close_all` (Quit, Update) shuts the pool: no window opens until `resume()`.
- A window closed while the read scrolls to the top becomes the safe "window closed" text (`scan.WINDOW_CLOSED`), not an exception text.

## Power (T06, helper version 33)
Added on 2026-12-12 by [T06](../plans/chat-read-speed/T06-power-aware.md). No new ADR: the concurrency model is the same and the API change is additive. [Change note](../changes/2026/2026-12-12-power-aware-warm-window.md).

- **Rules** (fixed constants in `laptop/warm.py`, not settings):
  - Plugged in, or battery unreadable in Automatic and Always full: keep the window, idle close `IDLE_PLUGGED_S` = 600 s, the light top refresh is allowed (the refresh itself is T08; only the rule and plumbing exist here).
  - On battery: keep the window, idle close `IDLE_BATTERY_S` = 180 s, top refresh off.
  - On battery below `LOW_BATTERY` = 20%: no warm window is kept; an idle one closes at the next tick. A window with a job queued or running is never closed for power; it closes at a later tick once the job is done. Read now and Send now launch on demand as before. This applies in every mode, including Always full.
  - Mode `full` ("Always full") uses the plugged-in rules; mode `min` ("Always save battery") uses the battery rules even when plugged in. Charging at any level counts as plugged in. Exactly 20% is not low.
- **The helper decides, the site only reports.** The pure function `warm.policy_for(mode, charging, level)` returns a `Policy` (`keep_warm`, `full_power`, `idle_s`, `top_refresh`). The page sends the reading and the mode and never computes the policy. A policy change never closes a busy window; it closes after the job.
- **The mode lives in this browser.** `localStorage` key `nyroPowerMode`: `auto` (default), `full`, `min`. No schema change, no server field, no helper file. The helper keeps the last value in memory; after a helper restart it uses `auto` until the next beat (30 s at most).
- **API (additive).** `POST /warm` takes `power` (missing, `null`, or `{"charging": true|false|null, "level": number|null}` with `0 <= level <= 1`) and `mode` (missing or `auto`, `full`, `min`). Missing means unreadable and `auto`. An invalid `power` or `mode` is a 400 for the whole beat. The 200 answer adds `policy` (`keep_warm`, `full_power`, `idle_s`, `top_refresh`). The level is never logged; only policy changes are, as fixed words.
- **Skew.** A T05 helper ignores the new keys (unknown keys are ignored), so it keeps the 10-minute rule. A T06 helper with a T05 site gets no power keys and acts as plugged in, `auto`. `HELPER_VERSION` is 33.
- **Alternatives rejected.** Idle times as a setting (more to explain; fixed constants are enough). The policy computed in the page (the helper owns the idle clock and must hold the rule). The mode stored on the server or in a helper file (a schema or file change for a per-browser choice; the other Settings switches already use `localStorage`).
- **Consequence: Chromium only.** `navigator.getBattery()` exists only in Chromium browsers (Chrome, Edge). Firefox and Safari report nothing, which counts as plugged in, so they keep the 10-minute rule.
- **Spoofed heartbeat** (accepted risk): see T16 in the threat model.
- **Unverified against the real site and real laptops:** the Battery Status API behaviour on real machines; a desktop with no battery may report charging at 100%; unreadable is treated as plugged in, except in Always save battery, which acts as on battery.

## Several windows (T07, helper version 34)
Added on 2026-12-13 by [T07](../plans/chat-read-speed/T07-warm-all-accounts.md). No new ADR: the owner-thread model is the same and the API change is additive. [Change note](../changes/2026/2026-12-13-warm-all-accounts.md). Several accounts at once is untested on TikTok. Unverified against the real site.

- **Cap `MAX_WARM_WINDOWS` = 3.** Each `launch_persistent_context` is a separate browser with its own processes; a user-data folder cannot share a browser. Estimate, unverified: a Chromium browser with the Messages page open uses roughly 300 to 600 MB, so three windows are about 1 to 2 GB on top of the owner's own browser. Five would be too much for an 8 GB laptop. The change note asks the owner to check the memory use once.
- **One step per tick, slowly.** At most one window is opening at any moment. After any open became ready or failed, the next open waits `OPEN_GAP_S` = 20 s; only the first open since the pool started is immediate. Closes go one per tick, `CLOSE_GAP_S` = 3 s apart, and come before opens, so the count stays under the cap. The gaps and the cap keep TikTok's possible reaction (rate limit, captcha) and the memory use small.
- **The account in use always has a slot.** `WarmPool.wanted()` lists it first; the other accounts follow in the order the site sent them; the list is cut to the cap with the active one kept.
- **`wanted()` rules** (policy from T06):
  - Plugged in: every linked account, up to the cap.
  - On battery: only the account in use, unless the owner turned on "Keep all accounts ready on battery" (`all_on_battery`).
  - Always minimized (`min`) acts as battery, so only the account in use unless the choice is on. Always full acts as plugged in.
  - Unreadable battery acts as plugged in only for Automatic and Always full; Always minimized stays on battery.
  - Below 20% battery (not charging): no window, in every mode, even with the choice on.
- **A problem stays with its account.** An account found signed out (`signin`), or showing no chat rows within `OPEN_WAIT_S` while signed in (`check`, possibly a captcha), is left out of `wanted()` and not reopened until a cold read or send of it succeeds (`clear_problem`). TikTok's captcha markup is not known, so a captcha is not detected directly. Other accounts carry on.
- **The site sends which accounts exist.** `POST /warm` takes `accounts` (profile keys of the linked accounts, the one in use first) and `all_on_battery`; the helper decides which are warm. The idle clock is the pool's last beat, shared by every window.
- **Closing.** A window with a queued or running job is never closed because it is unwanted; it closes at a later tick. `POST /warm/close` with a profile closes that window and keeps it closed until the next beat; closing the account in use does not close the others. The Settings switch "Keep TikTok ready" off sends `POST /warm/close` with no profile, which closes every window.
- **Skew.** A T05 or T06 helper ignores `accounts` and `all_on_battery` and keeps only the account in use. A T07 helper with an older site gets no `accounts` and keeps only the account in use, as before. `HELPER_VERSION` is 34.
- **Same safety rules per profile.** No window opens while any run is going; a profile folder is used by at most one browser; a send for account B uses B's window or the cold path, never A's.
- **Alternatives rejected.** A cap above 3 (memory, and more accounts open at once on TikTok); opening windows in parallel (the same risk, and a memory spike); warming unlinked accounts (nothing to read); guessing captcha markup (cannot be verified).

## Alternatives considered
- **Keep the idle clock in the page** (the site closes the window when it has been quiet): rejected. A closed tab, a sleeping laptop or a crashed page would leave the window open for ever; the helper is the one that knows.
- **A freeze or minimise step** to lower the cost of an idle window: rejected, extra window handling that cannot be verified here; the window is simply closed when idle.
- **Run jobs on the request thread** (share Playwright across threads): rejected, the sync API breaks when used from another thread.

## Consequences (good and bad)
- Good: Read now and Send now skip the browser launch while the owner is on the site; every failure still ends in today's cold path.
- Good: no new dependency, no schema change, no change to what a read or send does once the page is open (`scan.read_page` and `sender.send_on_page` are the old bodies, extracted).
- Bad: a hidden browser stays open for up to about 10 minutes plugged in (3 minutes on battery, see Power) after the owner leaves the site (accepted risk, see T16 in the threat model). It uses memory and keeps the TikTok profile folder in use, so Connect has to close it first.
- Bad: a long-lived page may stop updating; the 15 minute reload is a guess.
- Bad: with several accounts, up to 3 hidden browsers stay open (memory and battery cost; TikTok may notice several signed-in accounts at once: unverified).
- Bad: a token holder can keep the windows open by sending heartbeats (still one pool, at most 3 windows; Quit, the Settings switch and Update close it).
- Unverified against the real site and real laptops: window flags, Page Visibility and focus behaviour, TikTok keeping a long-open Messages page live.
