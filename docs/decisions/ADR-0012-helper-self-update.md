# ADR-0012: How the laptop helper gets new versions
- Status: accepted, option 3 built (owner chose one click per update, 2026-11-05)
- Date: 2026-11-05
- Relates to: [ADR-0006](ADR-0006-installer-autostart-pairing.md), [ADR-0007](ADR-0007-downloadable-installer.md), [ADR-0008](ADR-0008-approve-pairing-on-laptop.md), [ADR-0011](ADR-0011-offer-uv-install.md); threat T18

## Context
The helper never updates itself. When `HELPER_VERSION` goes up (versions 4 to 9 all did), the owner sees a toast or "out of date" on Settings, then runs the setup again (the `curl` line or the downloaded file). The guided setup (2026-11-05) made that easier, but it is still a manual run every time, and a helper that is not updated keeps working badly until someone notices.

What the helper is: a program that controls a browser holding the owner's TikTok login and sends messages from it. Whoever can change the helper's code can do anything the owner's TikTok session can, and run code as the owner on the laptop. Today the owner starts every code change by hand, so a compromised site (Render account, a bad deploy, a stolen login) still needs the owner to run a file. Any automatic update removes that step, so this is a security decision, not a convenience one.

## Options
1. **Do nothing (status quo).** Manual setup run per version. Safest; slowest; owners fall behind.
2. **Silent self-update.** At login or start the helper asks the site for its version; if newer, it downloads `bundle.zip`, replaces itself and restarts. No owner action.
3. **Update on one click from the page.** The toast and Settings get an **Update helper** button. It calls a new token-guarded helper route (`POST /update`); the helper downloads the bundle from its own `--site`, checks it, swaps it in and restarts. No terminal, no file, no OS warning, and still an owner action every time.
4. **Signed updates.** The bundle is signed with a key that is not on the web server (kept offline or in CI); the helper holds the public key from install time and refuses anything it cannot verify. Combines with 2 or 3 to make a hacked site unable to push code.

## Recommendation
Build **3 now**; leave **2** out until **4** exists, then allow 2 on top of 4 if wanted.

- 3 removes what actually hurts (finding and running a file, OS warnings, `uv`), and keeps an owner decision in front of every code change, matching ADR-0006's "nothing runs unasked" and ADR-0008's approve-on-the-laptop idea.
- 2 on its own makes the site (and anything that can push to it) a remote code execution path on every owner's laptop with no human in the loop. Not acceptable without 4.
- 4 is worth it only when the helper is used by people other than the owner or silent updates are wanted; it adds a signing key to protect (the repository rules on secrets apply), key rotation and a verification library or stdlib workaround. Ask before adding that dependency.

## Design sketch for option 3 (to be turned into a plan before any code)
- New `POST /update` on the helper, same checks as every route (token, exact site Origin, loopback Host), refused with 409 while a run or scan is going. Body empty; the source is only the helper's own saved `--site`, never a value from the request.
- Download `<site>/inbox/laptop/bundle.zip` with a size cap, unpack into a new folder next to the current one, accept only the known file names (`laptop/*.py`, `pyproject.toml`; no paths with `..` or absolute paths), and require the new `HELPER_VERSION` to be higher than the running one (no downgrade).
- Keep the previous folder; switch by renaming; restart through the existing launchd / Startup entry; if the new helper does not answer `/status` with the new version within about 20 seconds, switch back and report "update failed, nothing changed". The token, site and browser profiles live outside the folder and are kept.
- Page: the toast and Settings show **Update helper**; after pressing it the page polls `/status` as the guided setup already does and says "Updated to version N". Helpers older than the first one with `/update` still need the manual setup once.
- Tests: refusal paths (no token, wrong origin, busy, same or lower version, bad zip names, oversized zip), swap and rollback with a fake restart; the real launchd/Startup restart on a real Mac and Windows PC stays a manual check.

## Consequences
- Good (3): one click instead of a file run; fewer outdated helpers; the owner still approves each change.
- Bad: new code in the most privileged place (the helper), so it needs its own threat-model entry (T22: a bad or hostile bundle replaces the helper) and tests; a failed swap could leave the owner without a working helper, hence the rollback.
- Bad: still trusts the site's bundle. Only option 4 removes that, and only for a compromised web server, not for a compromised signing key.
- Accepted: owners on a helper older than the update route get one last manual setup.

## Questions for the owner
1. Is one click per update acceptable, or do you want fully silent updates (which then requires signing, option 4)?
2. Is it only you using this, or others too? Others raise the bar for signing.
3. If signing is wanted: where would the private key live (CI secret, your own machine)?

## Outcome (2026-11-05)
Option 3 is built: `laptop/updater.py`, `POST /update` and `can_update` in the helper (version 13), the **Update helper now** button on Settings. See [the change](../changes/2026/2026-11-05-one-click-helper-update.md) and T22.

Differences from the sketch above:
- **No automatic roll-back after the restart.** The helper cannot supervise its own replacement safely (launchd tracks the process, and a second process could be killed with it). Instead the new code is started once in a separate Python on a free port before any live file changes, and a swap failure puts the old files back. The previous files stay in `.update-old` next to the helper; if a restarted helper still fails, the manual setup replaces it.
- A helper older than version 13 has no `/update`, so it needs the manual setup one last time.
- The restart is `uv run ...` (Mac, in place) or a detached new process (Windows), the same command as the start-at-login entry. A new package in `pyproject.toml` that the old environment lacks fails the start-up check, so that update must use the manual setup.
- Restart paths (helper version 22, [change](../changes/2026/2026-11-18-update-restart-keeps-helper-running.md)): Windows starts the new process with `CREATE_NO_WINDOW` only (the earlier `DETACHED_PROCESS` made a visible console); Mac under launchd uses `exec` in place; Mac from a terminal and Linux start a detached process in a new session. The 21 to 22 update still restarts with the old code.
