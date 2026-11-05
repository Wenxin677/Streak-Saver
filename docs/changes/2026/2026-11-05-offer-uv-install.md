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
