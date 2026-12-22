# Docs Index

Read this first, then open only the files relevant to the task. Directory layout and conventions: [rules/documentation-system.md](rules/documentation-system.md).

## Operating rules (`rules/`)

- [rules/standards.md](rules/standards.md): standards table; linter and convention rules.
- [rules/security-optimization-architecture.md](rules/security-optimization-architecture.md): security, optimization and architecture rules.
- [rules/workflow.md](rules/workflow.md): Understand, Plan, Simulate, Stress test, Implement, Verify, Document.
- [rules/simplicity.md](rules/simplicity.md): YAGNI, dependency and abstraction limits.
- [rules/documentation-system.md](rules/documentation-system.md), [rules/doc-templates.md](rules/doc-templates.md): docs layout and templates.
- [rules/testing.md](rules/testing.md), [rules/git.md](rules/git.md), [rules/communication-honesty.md](rules/communication-honesty.md), [rules/definition-of-done.md](rules/definition-of-done.md), [rules/subagents.md](rules/subagents.md).
- `../.claude/agents/`: the project subagents (lead-architect, builders, reviewers, project-manager); how they are used is in [rules/subagents.md](rules/subagents.md) section 10.

These rules were carried over from the Computer Science A project, with its agent-communication branch left out (this repo has none).

## Security audit (`../security/`)

- [../security/SECURITY_AUDIT_REPORT.md](../security/SECURITY_AUDIT_REPORT.md): findings and their status; the other audit documents sit beside it.
- [../security/PRODUCTION_SECURITY_CHECKLIST.md](../security/PRODUCTION_SECURITY_CHECKLIST.md): readiness verdict and owner actions before deploy.

## Architecture (`architecture/`)

- [architecture/overview.md](architecture/overview.md): what the app does, stack, apps, layout, the one daily flow.
- [architecture/components/inbox.md](architecture/components/inbox.md): the TikTok connection (laptop browser login only, no stored session), the chat import, the streak picker, streak detection.
- [architecture/components/streaks.md](architecture/components/streaks.md): who is still to be sent to, the send log the laptop reports into, the send settings, alerts.
- [architecture/components/laptop-bot.md](architecture/components/laptop-bot.md): experimental pyautogui bot that runs on the owner's laptop and clicks through the browser; the local helper behind the Settings buttons; guided capture.
- [architecture/components/deployment.md](architecture/components/deployment.md): Render (free web service only), env vars, connecting TikTok from the laptop.

## Decisions (`decisions/`)

- [decisions/ADR-0001-tiktok-via-browser.md](decisions/ADR-0001-tiktok-via-browser.md): TikTok has no inbox API, so a signed-in headless browser does the work.
- [decisions/ADR-0002-worker-on-render.md](decisions/ADR-0002-worker-on-render.md): a separate always-on worker sends at the set time (superseded by ADR-0010).
- [decisions/ADR-0004-paste-cookie-connect.md](decisions/ADR-0004-paste-cookie-connect.md): connect TikTok by pasting the login cookie on the Settings page (superseded by ADR-0010).
- [decisions/ADR-0005-local-laptop-helper.md](decisions/ADR-0005-local-laptop-helper.md): a token- and origin-guarded helper on 127.0.0.1 lets the Settings page start the laptop bot.
- [decisions/ADR-0006-installer-autostart-pairing.md](decisions/ADR-0006-installer-autostart-pairing.md): a one-time installer starts the helper at login; the Connect button pairs with it through a short one-shot window.
- [decisions/ADR-0007-downloadable-installer.md](decisions/ADR-0007-downloadable-installer.md): the Settings page hands out the installer; the helper code comes from the site, not a project folder.
- [decisions/ADR-0008-approve-pairing-on-laptop.md](decisions/ADR-0008-approve-pairing-on-laptop.md): Connect pairs through an Allow prompt on the laptop when no pairing window is open.
- [decisions/ADR-0009-connect-reads-chats-in-laptop-browser.md](decisions/ADR-0009-connect-reads-chats-in-laptop-browser.md): Connect opens a browser window on the laptop, reads every chat, and the site asks which chats have a streak.
- [decisions/ADR-0011-offer-uv-install.md](decisions/ADR-0011-offer-uv-install.md): the installer offers to install `uv` when it is missing, and only after a yes.
- [decisions/ADR-0012-helper-self-update.md](decisions/ADR-0012-helper-self-update.md): accepted: the helper updates itself on one click from Settings; no silent updates until updates are signed.
- [decisions/ADR-0013-read-timing-in-scan-stats.md](decisions/ADR-0013-read-timing-in-scan-stats.md): accepted: the read's phase times travel in `GET /scan` `stats.times`; the save time is measured by the page; Settings shows one line.
- [decisions/ADR-0014-partial-reads-never-hide-a-chat.md](decisions/ADR-0014-partial-reads-never-hide-a-chat.md): accepted: `POST /inbox/import/` takes an optional `partial` flag; a partial read hides no chat, counts no miss and makes no rename suggestion.
- [decisions/ADR-0015-quick-read-on-site-open.md](decisions/ADR-0015-quick-read-on-site-open.md): accepted: the on-open read may stop after 10 unchanged chats in a row once every streak chat was read; `GET /inbox/read-plan/`, `POST /scan` `known`/`quick` (128 KB cap), fallback to a full read on any oddity.
- [decisions/ADR-0016-compare-check-for-the-quick-read.md](decisions/ADR-0016-compare-check-for-the-quick-read.md): accepted: after a full read the helper says where a quick read would have stopped (`stats.quick_stop_at`), the server counts the streak chats it would have missed (`compare_at` / `quick_miss`), and Settings shows the count from this browser's storage; no schema change.
- [decisions/ADR-0017-warm-window-owner-thread.md](decisions/ADR-0017-warm-window-owner-thread.md): accepted: one hidden TikTok window per wanted account (up to 3 since T07), each run by its own owner thread; the helper keeps the idle clock (600 s idle close, 900 s stale reload); the site sends heartbeats (`POST /warm`); any warm failure falls back to the cold launch. Power rules (T06): 180 s idle on battery, no window below 20% battery, owner mode auto/full/min. Several windows (T07): up to 3, one per linked account, opened one at a time 20 s apart; `POST /warm` takes `accounts` and `all_on_battery`. Kept list and top refresh (T08): the opening read keeps the last full read in memory, `seq` in each `/warm` entry, `READ_GATE` for the shared read stats.
- [decisions/ADR-0018-send-and-read-all-accounts-from-the-page.md](decisions/ADR-0018-send-and-read-all-accounts-from-the-page.md): accepted: the page drives Send all / Read all one helper call at a time, one account after the other (sends superseded by ADR-0019); pause on sign-in or check, resume by hand only; `nyroRunAll` kept 12 h; inline account switch with a reload fallback; helper `busy` and `problem_kind` (version 36); `GET /streaks/send-list/<pk>/`.
- [decisions/ADR-0019-send-two-accounts-together.md](decisions/ADR-0019-send-two-accounts-together.md): accepted: Send all may send two accounts at once (`together` on `POST /run`, cap 2, per-profile stop, `runs` in `/status`, helper version 37, off switch `nyroRunTogether`); one account in several windows not built; unverified against TikTok.
- [decisions/ADR-0003-send-now-free-hosting.md](decisions/ADR-0003-send-now-free-hosting.md): Send now on the free web service; the schedule waits for a worker (superseded by ADR-0010).
- [decisions/ADR-0010-remove-server-side-tiktok.md](decisions/ADR-0010-remove-server-side-tiktok.md): the server-side TikTok connection (cookie, headless browser, worker, cron) is removed; only the laptop browser login stays.

## Plans (`plans/`)

- [plans/chat-read-speed/README.md](plans/chat-read-speed/README.md): the approved plan to make the chat read faster (timing log, quick read, warm window, power-aware, all accounts), task order T01 to T09 (T09 built, PR pending) and how each task runs; one file per task beside it.

## Failures (`failures/`)

- [failures/2026-12-13-stale-window-tests-depend-on-uptime.md](failures/2026-12-13-stale-window-tests-depend-on-uptime.md): two warm-window tests passed only after 15 minutes of machine uptime; they now use a clock-relative stale time.

## Security, testing

- [security/threat-model.md](security/threat-model.md): assets, threats, mitigations, accepted risks.
- [testing/strategy.md](testing/strategy.md): what is tested and what cannot be without a real account.
- [backlog.md](backlog.md): deferred items, each with a trigger.

## Changes (`changes/`)

- [changes/2026/2026-12-20-dashboard-minimal-week-first.md](changes/2026/2026-12-20-dashboard-minimal-week-first.md): the dashboard drops Next up, Top streaks and the Nyro box; the Today box with the weekly tracker leads the right column.
- [changes/2026/2026-12-19-dashboard-button-cleanup.md](changes/2026/2026-12-19-dashboard-button-cleanup.md): dashboard buttons cleaned up: "See your streaks" is a text link in the sentence, "Send to" chips on one row, Send all filled, equal button grid, short Read all hint, slim Background row.
- [changes/2026/2026-12-19-stop-background-activity.md](changes/2026/2026-12-19-stop-background-activity.md): a "Background" box on the dashboard with Stop/Start background activity, sharing the Settings `nyroWarm` switch and `nyro:warm` event.
- [changes/2026/2026-12-14-send-two-accounts-together.md](changes/2026/2026-12-14-send-two-accounts-together.md): Send all sends two accounts at once (helper version 37: `together`, `/stop` profile body, `runs[]`, send times in `stats.times`; page `startTogether` and `run-all.js` pump); off switch `nyroRunTogether`; real TikTok behaviour unverified.
- [changes/2026/2026-12-13-dashboard-bigger-nyro-scene.md](changes/2026/2026-12-13-dashboard-bigger-nyro-scene.md): the footer under Nyro is one slim row, Send all and Read all move to a "Both accounts" box in the right column, and the dashboard drops its bottom send progress bar.
- [changes/2026/2026-12-13-all-accounts-send-read.md](changes/2026/2026-12-13-all-accounts-send-read.md): Send all and Read all for several accounts one after the other from the dashboard, an Accounts box with live rows and rings, account tabs on Streaks, an inline account switch, `GET /streaks/send-list/<pk>/`, helper `busy` and `problem_kind` (helper version 36).
- [changes/2026/2026-12-13-fast-read-now-warm.md](changes/2026/2026-12-13-fast-read-now-warm.md): a new warm window reads the whole list once and keeps it in memory; Read now is a quick read in a ready window; a change at the top of the list raises `seq` and the site starts a quiet quick read; `READ_GATE` serialises reads (helper version 35).
- [changes/2026/2026-12-13-warm-all-accounts.md](changes/2026/2026-12-13-warm-all-accounts.md): the helper keeps a hidden window for each linked account, up to 3, opened one at a time; `POST /warm` takes `accounts` and `all_on_battery`; Settings checkbox "Keep all accounts ready on battery" (helper version 34).
- [changes/2026/2026-12-12-power-aware-warm-window.md](changes/2026/2026-12-12-power-aware-warm-window.md): the site reports battery state and the owner's power mode with each heartbeat; the helper keeps the window 600 s plugged in, 180 s on battery, none below 20%; Settings "Power use" radio group; `POST /warm` takes `power` and `mode` (helper version 33).
- [changes/2026/2026-12-12-warm-window.md](changes/2026/2026-12-12-warm-window.md): the helper keeps one hidden TikTok window open for the active account while the site is open; Read now and Send now use it; new `POST /warm` and `POST /warm/close`; Settings switch "Keep TikTok ready" (helper version 32).
- [changes/2026/2026-12-12-quick-read-compare-check.md](changes/2026/2026-12-12-quick-read-compare-check.md): after every full read Settings shows how many streak chats a quick read would have missed; full reads send `known`; the import takes `compare_at` (helper version 31).
- [changes/2026/2026-12-12-quick-read.md](changes/2026/2026-12-12-quick-read.md): the read on site open can stop early (quick read) and posts `partial: true`; new `GET /inbox/read-plan/`; `/scan` takes `known` and `quick` (helper version 30).
- [changes/2026/2026-12-12-partial-read-import.md](changes/2026/2026-12-12-partial-read-import.md): the import accepts a `partial` flag; a partial read hides no chat and counts no miss (nothing sends it yet).
- [changes/2026/2026-12-12-read-timing-log.md](changes/2026/2026-12-12-read-timing-log.md): the chat read records launch, page, names, scroll, end-of-list and total times; Settings shows them with the save time (helper version 29).
- [changes/2026/2026-12-03-theme-switch-no-view-transition.md](changes/2026/2026-12-03-theme-switch-no-view-transition.md): the light/dark switch changes at once with no view transition (supersedes the circle reveal) after the tab showed "Aw, Snap!".
- [changes/2026/2026-12-02-streak-card-ring.md](changes/2026/2026-12-02-streak-card-ring.md): Streaks cards show the state as a ring around the avatar (orange to send, green sent, dashed grey waiting or paused) with one short state word, and no day count.
- [changes/2026/2026-12-02-recheck-missing-chat-on-send.md](changes/2026/2026-12-02-recheck-missing-chat-on-send.md): Send now reloads TikTok's Messages page and looks once more for a chat it could not find before reporting it missing (helper version 23).
- [changes/2026/2026-12-02-hide-chats-gone-from-tiktok.md](changes/2026/2026-12-02-hide-chats-gone-from-tiktok.md): chats a read no longer lists are hidden (no streak: first miss; streak: second miss in a row) and come back when listed again (migration `inbox/0011`).
- [changes/2026/2026-12-04-steadier-faster-chat-read.md](changes/2026/2026-12-04-steadier-faster-chat-read.md): "X sent a video" and lone media words are never chat names, a chat read before its picture or name loaded is filled in by a later read, the laptop read skips the unused badge walk, and change and name polling is faster (helper version 27).
- [changes/2026/2026-12-03-chat-names-not-messages.md](changes/2026/2026-12-03-chat-names-not-messages.md): rows whose name was guessed from their text (no link, no @name, no name label) are no longer chats, system lines such as "Message request accepted" are never names, and the fake chats earlier reads stored are hidden by the existing missing-chat hide (helper version 26).
- [changes/2026/2026-12-02-theme-circle-reveal.md](changes/2026/2026-12-02-theme-circle-reveal.md): the light / dark switch grows the new theme as a circle from the pressed toggle (instant with reduced motion or no view transitions), the sun and moon turn into each other, and the browser bar colour now follows the theme.
- [changes/2026/2026-12-02-send-only-to-waiting-chats.md](changes/2026/2026-12-02-send-only-to-waiting-chats.md): the dashboard can send to only the chats still waiting, from a menu beside Send now and from Nyro's bubble; Send now is unchanged.
- [changes/2026/2026-12-02-change-notices-as-popups.md](changes/2026/2026-12-02-change-notices-as-popups.md): the dashboard's "Changed" card (name or picture changed) is now pop-ups in the top-right that count down 4 s and fold away; closing one dismisses it on the server.
- [changes/2026/2026-12-02-faster-chat-read.md](changes/2026/2026-12-02-faster-chat-read.md): the chat read moves on as soon as the list changes (not a flat 2.5 s), nudges a list stuck at its end, ends after 5 quiet rounds, re-checks loading names every 250 ms (helper version 23).
- [changes/2026/2026-12-02-faster-send-now.md](changes/2026/2026-12-02-faster-send-now.md): Send now is faster at the same 1.5 s pacing: link rows not waited for, a short look at the top rows for a chat never met, a failed chat retried at once, sticker given up after two failures, the pause before the read so the right row is clicked (helper version 24).
- [changes/2026/2026-11-27-nyro-incubator-pod.md](changes/2026/2026-11-27-nyro-incubator-pod.md): Nyro sleeps standing in a capsule incubator (after the Pokémon GO Egg Incubator) with a glass door that opens as it walks in and closes once it sleeps, dark instead of lit; the bed is gone; more things in the room.
- [changes/2026/2026-11-29-profile-card-streak-hero.md](changes/2026/2026-11-29-profile-card-streak-hero.md): the profile card leads with a flame and the live streak count, full-width Send now and Read chats, accounts as chips and a quiet footer.
- [changes/2026/2026-11-29-profile-card-loads-ahead.md](changes/2026/2026-11-29-profile-card-loads-ahead.md): the profile card is fetched after the page loads and when the pointer reaches the chip, so it opens already filled in instead of on "Loading…".
- [changes/2026/2026-12-02-faster-account-switch.md](changes/2026/2026-12-02-faster-account-switch.md): a switch answers with the new account's card, so the reloaded page opens it with no second fetch; the pet starts after the card and pauses during the switch (card ready 1807 to 289 ms, 2306 to 543 ms at 100 ms latency).
- [changes/2026/2026-11-28-open-on-dashboard.md](changes/2026/2026-11-28-open-on-dashboard.md): a fresh tab opens on the dashboard; a refresh stays on the same page.
- [changes/2026/2026-11-27-profile-card-account-switcher.md](changes/2026/2026-11-27-profile-card-account-switcher.md): the profile card lists your TikTok accounts with an In use marker and switches in one tap (page reloads, card reopens); also Add account, Read chats, Send now, a Nyro status line, and Theme / Log out; Settings says In use.
- [changes/2026/2026-11-27-dashboard-shows-new-renamed-missing-chats.md](changes/2026/2026-11-27-dashboard-shows-new-renamed-missing-chats.md): the dashboard shows new chats, changed names or pictures and "Chat not found" from stored state (migration `inbox/0010`), so a reload keeps them.
- [changes/2026/2026-11-25-read-now-without-token.md](changes/2026/2026-11-25-read-now-without-token.md): Read now shows a toast with an Open Settings link when this browser has no saved Nyro token, instead of doing nothing.
- [changes/2026/2026-11-18-update-restart-keeps-helper-running.md](changes/2026/2026-11-18-update-restart-keeps-helper-running.md): the update restart no longer opens a console on Windows or ties Nyro to a terminal on Mac and Linux, so closing a window no longer stops Nyro (helper version 22).
- [changes/2026/2026-11-18-read-now-button.md](changes/2026/2026-11-18-read-now-button.md): a Read now button on the dashboard starts a chat read at once and waits while it runs.
- [changes/2026/2026-11-18-read-progress-renames-not-found-own-name.md](changes/2026/2026-11-18-read-progress-renames-not-found-own-name.md): a read progress bar on the dashboard; a "Same person?" card replaces Next up; a "Chat not found" pop-up with possible matches; faster sends (helper version 21); the account is named after the signed-in @name.
- [changes/2026/2026-11-18-nyro-sign-in-living-room.md](changes/2026/2026-11-18-nyro-sign-in-living-room.md): the sign-in page shows Nyro in a living room (desk with a glowing laptop, sideboard, lamp, plants, pouf) drawn by the same renderer; new browser tests.
- [changes/2026/2026-11-14-nyro-time-of-day.md](changes/2026/2026-11-14-nyro-time-of-day.md): Nyro's room follows the browser's clock: sky, sun, moon and clouds in the window, a patch of light through it, and light that changes from sunrise to night with Nyro's sleep laid on top.
- [changes/2026/2026-11-14-nyro-bed-and-bedding.md](changes/2026/2026-11-14-nyro-bed-and-bedding.md): Nyro's bed has a frame with posts and rails, a mattress, sheet, two pillows, a quilted duvet and a throw; the duvet no longer goes through the footboard and breathes with Nyro.
- [changes/2026/2026-11-14-send-now-progress-survives-tab-change.md](changes/2026/2026-11-14-send-now-progress-survives-tab-change.md): Send now keeps showing a busy button and a progress bar with a percentage after a tab change or reload; the helper (version 20) reports how many chats are done.
- [changes/2026/2026-11-13-confirm-remove-button.md](changes/2026/2026-11-13-confirm-remove-button.md): the Remove undo bar/tile has a Confirm remove button beside Undo that removes the chat at once.
- [changes/2026/2026-11-12-dashboard-faces-next-up-settings-boxes.md](changes/2026/2026-11-12-dashboard-faces-next-up-settings-boxes.md): Dashboard column: a weekly tracker (a flame on each day something was sent) and a "Next up" block replace the tally and the "Needs you" list; Settings groups every option in boxes and tiles; Settings accessibility fixes.
- [changes/2026/2026-11-12-streak-cards-dashboard-column-settings-nav.md](changes/2026/2026-11-12-streak-cards-dashboard-column-settings-nav.md): Streaks and No streak shown as cards, filter bar moved under the title, organized side panels, a flame on the Streaks tab, a tidier Dashboard column (three panels), a new Settings section list.
- [changes/2026/2026-11-13-progress-bar-instead-of-skeleton.md](changes/2026/2026-11-13-progress-bar-instead-of-skeleton.md): a slow page change shows a thin progress bar along the top and a slight dim, not grey skeleton blocks over a dimmed page.
- [changes/2026/2026-11-13-page-transitions-and-load-speed.md](changes/2026/2026-11-13-page-transitions-and-load-speed.md): a tab change fades and slides `#main` in about 300 ms; one script (`nav.js`) makes the newest click win and swaps only `#main` on Back and Forward, keeps scroll positions and shows a skeleton only for slow pages; HTML is gzipped and static files are hashed and cached for a year (Streaks page 325 KB to 97 KB cold, layout shift 0.24 to 0).
- [changes/2026/2026-11-11-preload-tabs.md](changes/2026/2026-11-11-preload-tabs.md): a tab's page is fetched when the pointer rests on it, it gets focus or a finger touches it, so the click shows a page that is already here; used once, kept 10 s in memory only, dropped on any save.
- [changes/2026/2026-12-01-preload-all-tabs-on-open.md](changes/2026/2026-12-01-preload-all-tabs-on-open.md): the other tabs are fetched in the background, one at a time, once a page has opened.
- [changes/2026/2026-12-01-preload-tabs-sooner.md](changes/2026/2026-12-01-preload-tabs-sooner.md): tab preload starts after 20 ms of hover or on press, and a preloaded page is kept 20 s.
- [changes/2026/2026-11-11-night-watch-look.md](changes/2026/2026-11-11-night-watch-look.md): a new look, Night Watch: flat ink-blue surfaces so Nyro is the only warm light, drawn icons instead of emoji, tally marks and rungs for the day's data, no gradients, glows or card borders.
- [changes/2026/2026-11-11-nyro-flame-moves-settings-tabs.md](changes/2026/2026-11-11-nyro-flame-moves-settings-tabs.md): Nyro gets a noise-shaped flame, new moves, hearts and a level; the dashboard shows its growth and the last seven days; Settings sections are tabs beside a glance column.
- [changes/2026/2026-11-10-laptop-redesign-nyro.md](changes/2026/2026-11-10-laptop-redesign-nyro.md): every page laid out for a laptop (sidebar, full-height stage for the 3D model, list beside the send panel); the model is named Nyro, like the helper.
- [changes/2026/2026-11-10-ember-look-and-streak-pet.md](changes/2026/2026-11-10-ember-look-and-streak-pet.md): warm, flat look on every page; the dashboard shows a 3D streak pet (first named Ember, now Nyro) whose mood follows today's sends.
- [changes/2026/2026-11-06-chats-survive-renames.md](changes/2026/2026-11-06-chats-survive-renames.md): a chat keeps its streak when the contact changes name, @name or picture: matched by TikTok's permanent number, plus a "same chat?" question for chats with no number (helper version 18).
- [changes/2026/2026-11-06-symbol-named-chats.md](changes/2026/2026-11-06-symbol-named-chats.md): chats named only by symbols ("^.^", a lone emoji) are kept; a time is no longer read as a name (helper version 18).
- [changes/2026/2026-11-06-fix-chat-rows-and-missed-chats.md](changes/2026/2026-11-06-fix-chat-rows-and-missed-chats.md): the tick box no longer breaks the Streaks rows; chats whose picture link changes mid-send are no longer passed over; the toast names chats not sent (helper version 16).
- [changes/2026/2026-11-06-unnamed-chats-and-undo-tile.md](changes/2026/2026-11-06-unnamed-chats-and-undo-tile.md): chats with no name or @name are kept as "Unnamed chat"; the Remove undo bar fills the removed tile (helper version 16).
- [changes/2026/2026-11-06-background-send-and-pick-chats.md](changes/2026/2026-11-06-background-send-and-pick-chats.md): Send now opens its window off the screen and closes it when done; tick chats on the Streaks list to send to only those (helper version 14).
- [changes/2026/2026-11-05-name-the-helper-nyro.md](changes/2026/2026-11-05-name-the-helper-nyro.md): the laptop helper is called Nyro on every screen; the first Settings section is Download Nyro.
- [changes/2026/2026-11-05-one-click-helper-update.md](changes/2026/2026-11-05-one-click-helper-update.md): an Update helper now button; the helper downloads, checks, swaps in and restarts itself (helper version 13).
- [changes/2026/2026-11-05-offer-uv-install.md](changes/2026/2026-11-05-offer-uv-install.md): both installers offer to install `uv` (typed yes) instead of stopping.
- [changes/2026/2026-11-05-guided-helper-setup.md](changes/2026/2026-11-05-guided-helper-setup.md): Settings setup box shows the Mac `curl` line first, explains the Mac and Windows warnings, and finds the helper by itself after setup starts.
- [changes/2026/2026-11-05-settings-one-section.md](changes/2026/2026-11-05-settings-one-section.md): Settings shows only the picked section again; the script was finding the wrong `data-settings` element.
- [changes/2026/2026-11-05-leave-out-lone-emoji-rows.md](changes/2026/2026-11-05-leave-out-lone-emoji-rows.md): rows named only by an emoji (a last message read as a name), with no profile link, are not chats and are hidden (helper version 12).
- [changes/2026/2026-11-05-same-name-chats-keep-their-identity.md](changes/2026/2026-11-05-same-name-chats-keep-their-identity.md): during a send, same-name chats without a link are found by their picture so a retry or second pass cannot hit the wrong one (helper version 11).
- [changes/2026/2026-11-05-send-misses-fewer-chats.md](changes/2026/2026-11-05-send-misses-fewer-chats.md): Send now waits for chat names, retries a failed chat once, and scrolls half a screen per step (helper version 12).
- [changes/2026/2026-11-05-header-background.md](changes/2026/2026-11-05-header-background.md): the fixed header has the page background behind it so rows do not show through.
- [changes/2026/2026-11-05-fixed-header.md](changes/2026/2026-11-05-fixed-header.md): the top bar stays fixed at the top while scrolling.
- [changes/2026/2026-11-05-helper-update-notice.md](changes/2026/2026-11-05-helper-update-notice.md): a toast on every page but Settings, once per tab, when the laptop helper is older than the site's version.
- [changes/2026/2026-11-05-send-in-one-pass-down-the-inbox.md](changes/2026/2026-11-05-send-in-one-pass-down-the-inbox.md): Send now reads the inbox once from the top and sends to each streak chat as it meets it, instead of searching for every chat (helper version 9).
- [changes/2026/2026-11-05-read-names-wait-for-rows.md](changes/2026/2026-11-05-read-names-wait-for-rows.md): the scan waits for each row to finish loading and reads the name (first line), not the last message (helper version 8).
- [changes/2026/2026-11-05-send-now-many-times.md](changes/2026/2026-11-05-send-now-many-times.md): Send now can be pressed many times a day; the streak still goes up only on the first good send.
- [changes/2026/2026-11-05-picker-in-all-chats-tab.md](changes/2026/2026-11-05-picker-in-all-chats-tab.md): The streak picker lives on the All chats tab; the old picker address redirects there.
- [changes/2026/2026-11-05-send-now-finds-chats.md](changes/2026/2026-11-05-send-now-finds-chats.md): Send now finds chats by the same key Connect stored (name read from row text, same-name chats) and scrolls down a step at a time from the top (helper version 7).
- [changes/2026/2026-11-04-faster-tab-switching.md](changes/2026/2026-11-04-faster-tab-switching.md): `pending()` reads today's sends in one query, not two per chat, so every tab runs about 10-17 queries instead of ~90.
- [changes/2026/2026-11-04-edit-streak-days.md](changes/2026/2026-11-04-edit-streak-days.md): an Edit button on each streak chat in the list changes its number of days.
- [changes/2026/2026-11-25-remove-days-counter.md](changes/2026/2026-11-25-remove-days-counter.md): the days counter and the Edit button are removed; a chat just has a streak or not.
- [changes/2026/2026-11-25-nyro-no-days-read-chats-button.md](changes/2026/2026-11-25-nyro-no-days-read-chats-button.md): Nyro no longer shows days; Read chats button on the Streaks tab.
- [changes/2026/2026-11-04-picker-tile-grid.md](changes/2026/2026-11-04-picker-tile-grid.md): the streak picker is a grid of tiles; tap to light a streak, search, All / Lit, sticky Save bar.
- [changes/2026/2026-11-04-hide-non-chats-on-page-open.md](changes/2026/2026-11-04-hide-non-chats-on-page-open.md): non-chat rows stored earlier are hidden when the Streaks page opens, not only on the next read.
- [changes/2026/2026-11-04-send-raises-streak-count.md](changes/2026/2026-11-04-send-raises-streak-count.md): a good send raises the chat's streak by one, once per local day.
- [changes/2026/2026-11-04-leave-out-non-chat-rows.md](changes/2026/2026-11-04-leave-out-non-chat-rows.md): rows with no profile link whose text is an activity line ("You shared a video") are not chats and are left out.
- [changes/2026/2026-11-04-streak-button-and-chat-names.md](changes/2026/2026-11-04-streak-button-and-chat-names.md): a Has a streak / Not a streak button on every chat; activity lines ("You sent a sticker") are not read as names (helper version 6).
- [changes/2026/2026-11-04-scan-details-same-name-chats.md](changes/2026/2026-11-04-scan-details-same-name-chats.md): same-named chats without a link are kept apart; the picker shows how the last read went (helper version 5).
- [changes/2026/2026-11-04-tiktok-order-and-harder-scroll.md](changes/2026/2026-11-04-tiktok-order-and-harder-scroll.md): chats listed in TikTok's order (new `position`); scan also uses the mouse wheel and waits longer.
- [changes/2026/2026-11-04-picker-roomier-layout.md](changes/2026/2026-11-04-picker-roomier-layout.md): picker rows on two lines with more room; the page says how many chats were read.
- [changes/2026/2026-11-04-all-chats-remove-new-alert.md](changes/2026/2026-11-04-all-chats-remove-new-alert.md): scan reads every chat (up to 1000); Remove with 5 second undo for chats without a streak; new-chat alert.
- [changes/2026/2026-11-04-multiple-tiktok-accounts.md](changes/2026/2026-11-04-multiple-tiktok-accounts.md): link up to five TikTok accounts, switch between them in Settings; one laptop browser folder per account (helper version 4).
- [changes/2026/2026-11-04-remove-pause-button.md](changes/2026/2026-11-04-remove-pause-button.md): the Pause / Resume button is gone from the Streaks list; the pause field and view stay.
- [changes/2026/2026-11-04-settings-steps-help-update.md](changes/2026/2026-11-04-settings-steps-help-update.md): Settings in four sections (Start here steps, What to send, Help, Advanced); Check helper / Update helper by helper version.
- [changes/2026/2026-11-04-remove-cookie-server-flow.md](changes/2026/2026-11-04-remove-cookie-server-flow.md): the cookie / saved-session flow and everything built on it (server Send now, checks, schedule, worker, cron) is removed; `TikTokAccount.session` dropped.
- [changes/2026/2026-11-04-one-send-now-button.md](changes/2026/2026-11-04-one-send-now-button.md): one Send now button (dashboard and Streaks) sends to every streak chat from the laptop; the server-side "signed you out" path is no longer used by any page.
- [changes/2026/2026-11-04-settings-redesign-trim-dashboard.md](changes/2026/2026-11-04-settings-redesign-trim-dashboard.md): Settings in the Reel Generator's look with sections, dashboard trimmed to the top figures, Auto-reply page removed, fire emoji by default, chats read when the site opens, tab switches swap only the page body.
- [changes/2026/2026-11-04-send-now-per-chat-all-chats-avatars.md](changes/2026/2026-11-04-send-now-per-chat-all-chats-avatars.md): Send now button on every chat (flame via the laptop), an All chats tab, profile pictures from the scan.
- [changes/2026/2026-11-04-send-from-connect-window.md](changes/2026/2026-11-04-send-from-connect-window.md): Run on my laptop sends from the Connect window; no pictures, results logged as Sent today.
- [changes/2026/2026-11-04-one-button-connect.md](changes/2026/2026-11-04-one-button-connect.md): one Connect button reads your chats on the laptop; the Streaks picker asks which have a streak.
- [changes/2026/2026-11-04-theme-toggle.md](changes/2026/2026-11-04-theme-toggle.md): light / dark switch button next to the name in the header; choice saved in the browser.
- [changes/2026/2026-11-02-laptop-helper-button.md](changes/2026/2026-11-02-laptop-helper-button.md): "Run on my laptop" and "Test run" buttons on Settings, the local helper, and the guided picture capture.
- [changes/2026/2026-11-04-approve-pairing-prompt.md](changes/2026/2026-11-04-approve-pairing-prompt.md): Connect shows an Allow / Don't allow prompt on the laptop instead of asking for a terminal command.
- [changes/2026/2026-11-04-installer-port-clash.md](changes/2026/2026-11-04-installer-port-clash.md): the installer no longer crashes when another program holds the helper port; default port is now 18765.
- [changes/2026/2026-11-04-downloadable-installer.md](changes/2026/2026-11-04-downloadable-installer.md): "Set up my Mac / Windows PC" buttons download an installer that fetches the helper from the site.
- [changes/2026/2026-11-04-installer-autostart-connect.md](changes/2026/2026-11-04-installer-autostart-connect.md): double-click installer, helper starts at login, Connect button pairs itself, always-on "Stop the bot".
- [changes/2026/2026-11-04-helper-stop-quit-launcher.md](changes/2026/2026-11-04-helper-stop-quit-launcher.md): Stop and Quit helper buttons, and double-click launchers for the laptop helper.
- [changes/2026/2026-11-04-settings-remove-cookie-and-terminal.md](changes/2026/2026-11-04-settings-remove-cookie-and-terminal.md): cookie form and terminal steps removed from Settings.
- [changes/2026/2026-11-02-settings-laptop-bot-first.md](changes/2026/2026-11-02-settings-laptop-bot-first.md): Settings leads with the laptop bot steps; the cookie connection is optional and collapsed.
- [changes/2026/2026-11-02-set-streaks-by-hand.md](changes/2026/2026-11-02-set-streaks-by-hand.md): TikTok's web page shows no streaks, so the owner types them in; grey flame while a reply is owed; Group tag.
- [changes/2026/2026-11-01-show-empty-inbox-report.md](changes/2026/2026-11-01-show-empty-inbox-report.md): a check with no chats is an error that shows rows, build and page labels on screen.
- [changes/2026/2026-11-01-shadow-dom-rows.md](changes/2026/2026-11-01-shadow-dom-rows.md): chat rows are read through Playwright locators, which reach into shadow DOM.
- [changes/2026/2026-11-01-read-rows-without-labels.md](changes/2026/2026-11-01-read-rows-without-labels.md): wait for rows to fill, fall back to the row's text for the name, log unreadable row structure.
- [changes/2026/2026-11-01-inbox-load-report.md](changes/2026/2026-11-01-inbox-load-report.md): wait 45 s for the inbox; when it doesn't load, log the page's `data-e2e` names and spot a captcha.
- [changes/2026/2026-11-01-live-chat-selectors.md](changes/2026/2026-11-01-live-chat-selectors.md): the chat list is found with TikTok's live `dm-new-conversation-*` names.
- [changes/2026/2026-11-01-keep-session-signed-in.md](changes/2026/2026-11-01-keep-session-signed-in.md): TikTok sign-out after connecting: whole Cookie header is the first choice, the browser sends a plain Chrome user agent.
- [changes/2026/2026-11-01-stuck-checking-button.md](changes/2026/2026-11-01-stuck-checking-button.md): a check that dies mid-run frees the Checking button within a minute (heartbeat).
- [changes/2026/2026-11-01-log-login-redirect.md](changes/2026/2026-11-01-log-login-redirect.md): a signed-out check logs the login page path it was sent to.
- [changes/2026/2026-11-01-async-guard-stuck-lock.md](changes/2026/2026-11-01-async-guard-stuck-lock.md): a failed check no longer leaves its lock held (Django's async guard disabled for the browser threads).
- [changes/2026/2026-11-01-dashboard-and-streaks-page.md](changes/2026/2026-11-01-dashboard-and-streaks-page.md): Dashboard first, Inbox becomes Streaks (streak / no streak), profile card, tab and dashboard animations.
- [changes/2026/2026-11-01-homeshare-gui.md](changes/2026/2026-11-01-homeshare-gui.md): new GUI: floating pill bar, blue pill buttons, highlighted headline, hero with a phone card.
- [changes/2026/2026-10-31-local-day-timezone.md](changes/2026/2026-10-31-local-day-timezone.md): the time zone is in the "What to send" card, so "today" is the owner's day, not UTC.
- [changes/2026/2026-10-31-send-run-heartbeat.md](changes/2026/2026-10-31-send-run-heartbeat.md): a long Send now run beats in the cache and is not marked failed while it still sends.
- [changes/2026/2026-10-31-verify-sticker-send.md](changes/2026/2026-10-31-verify-sticker-send.md): a send is confirmed by counting messages; an unconfirmed sticker falls back to the emoji.
- [changes/2026/2026-10-31-stale-streaks.md](changes/2026/2026-10-31-stale-streaks.md): chats missing from a check lose their streak count.
- [changes/2026/2026-10-31-full-inbox-stable-handles.md](changes/2026/2026-10-31-full-inbox-stable-handles.md): the chat list is scrolled to the end; chats are keyed on the profile link.
- [changes/2026/2026-10-31-reuse-messages-page.md](changes/2026/2026-10-31-reuse-messages-page.md): the Messages page is reused between sends.
- [changes/2026/2026-10-31-cron-endpoint.md](changes/2026/2026-10-31-cron-endpoint.md): `POST /streaks/cron/run/` with a secret, called by a GitHub Actions timer, runs the schedule on the free plan.
- [changes/2026/2026-10-31-telegram-alerts.md](changes/2026/2026-10-31-telegram-alerts.md): Telegram alerts for a sign-out, a chat that failed 3 times, and a lost streak.
- [changes/2026/2026-10-31-check-inbox-dry-run.md](changes/2026/2026-10-31-check-inbox-dry-run.md): Check inbox now on the Inbox page; Test connection also does a dry run that sends nothing.
- [changes/2026/2026-10-31-pause-chats-and-install.md](changes/2026/2026-10-31-pause-chats-and-install.md): pause one chat; the site is installable (manifest, service worker, offline page).
- [changes/2026/2026-10-31-batch-docs-and-ci.md](changes/2026/2026-10-31-batch-docs-and-ci.md): shared docs, env vars and the CI workflow for the ten changes above.
- [changes/2026/2026-10-31-connect-from-settings.md](changes/2026/2026-10-31-connect-from-settings.md): Settings page with a guided paste-cookie connect and Test connection.
- [changes/2026/2026-10-31-send-now.md](changes/2026/2026-10-31-send-now.md): Send now button, schedule behind Coming soon, free Render deploy.
- [changes/2026/2026-10-30-initial-build.md](changes/2026/2026-10-30-initial-build.md): first build, copied from the Computer Science A project.
- [changes/2026/2026-11-01-boost-tab-links.md](changes/2026/2026-11-01-boost-tab-links.md): tab links swap the page body with htmx instead of reloading.
