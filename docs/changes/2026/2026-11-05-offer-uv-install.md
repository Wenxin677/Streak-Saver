# Installers offer to install uv
- Date: 2026-11-05
- Type: change
- Related: [ADR-0011](../../decisions/ADR-0011-offer-uv-install.md), [guided helper setup](2026-11-05-guided-helper-setup.md)

## Problem
Both installers stopped with "uv is not installed" and a link, so a laptop without `uv` could not finish setup from the Settings page.

## Approach (and alternatives rejected)
- Mac script and Windows `.bat` (`inbox/laptop_install.py`) print the exact uv installer command when `uv` is missing, ask `Install uv now? [y/N]`, run it only on `y`, then look for `uv` again (Mac `~/.local/bin`, Windows `%USERPROFILE%\.local\bin`) and stop with a message if it is still missing. Settings help text updated to say so.
- Rejected: silent install (ADR-0006), a packaged app (bigger project). See the ADR.

## Files touched
`inbox/laptop_install.py`, `templates/inbox/connection.html`, `inbox/tests/test_laptop_install.py`, docs (ADR-0011, ADR-0007 note, laptop-bot, index).

## Verification (commands run + results)
- Mac script run in bash with fake `curl`, `unzip` and `uv` and no real uv on `PATH`: answer `y` ran uv's installer, found `uv`, downloaded and unpacked the helper and called `helper.py install`; answer `n` stopped with the manual message and downloaded nothing. `bash -n` clean.
- New test checks the question comes before the installer in both scripts; `inbox` tests, ruff check and format run (results in the commit message and the reply).
- Not verified: the Windows `.bat` on a real PC (printed and read only), a real uv install, `^|` echo escaping in cmd, and astral.sh being reachable from the owner's network.

## Manual checklist (needs a real machine; not run yet)
Do these on a Mac and a Windows PC that have no `uv`, using the deployed site, signed in. Tick each and note the result. Pre-checked in the sandbox (page text, the served `install.sh`, `.zip` and `.bat` download, the Mac script end to end with a faked uv step): those parts are not repeated here.

Mac (no uv):
1. Settings, Start here, press Check helper. The setup box shows the `curl` line first and the Windows part is hidden.
2. Press Copy line, paste in Terminal, Enter. It prints the uv command and asks `Install uv now? [y/N]`. The page says "Waiting for the setup to finish...".
3. Type `n`. It stops with "Setup needs uv" and downloads nothing. Run the line again.
4. Type `y`. uv installs, the helper unpacks into `~/StreakSaverLaptop`, the helper starts. Within about 3 seconds of it finishing, the page says "Helper found. Next: press Connect in step 2." with no Allow prompt.
5. Close Terminal, press Check helper again: still "up to date".
6. Repeat from step 2 with the zip: download, open, see the "cannot check the developer" box, right-click, Open, Open. Confirm the steps on the page match what appeared.

Windows (no uv):
1. Same page: the Windows download shows, the Mac box is hidden.
2. Open the downloaded `.bat`. Confirm the "Windows protected your PC" wording, More info, Run anyway.
3. The window prints the uv command (the `|` shows as `|`, not a stray `^`) and asks `Install uv now? [y/N]`.
4. Answer `n`: it stops with "Setup needs uv". Run again, answer `y`: uv installs and, in the same window, `where uv` finds it (this is the `%USERPROFILE%\.local\bin` PATH assumption) and the helper installs.
5. The page finds the helper and says "Helper found" without pressing Check helper.

Either system: with uv already installed, no question is asked. With astral.sh blocked (offline or filtered network), answer `y` and confirm the failure message is clear. Record anything that differs and fix the wording or script before relying on this.
