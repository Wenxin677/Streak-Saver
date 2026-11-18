# Update restart keeps Nyro running
- Date: 2026-11-18
- Type: fix
- Related: [ADR-0012](../../decisions/ADR-0012-helper-self-update.md), [one-click update](2026-11-05-one-click-helper-update.md)

## Problem
After **Update Nyro now**, a terminal window opened. Closing it stopped Nyro, and Settings asked for the setup again.

## Cause
- Windows: the restart used `DETACHED_PROCESS | CREATE_NO_WINDOW`. Windows ignores `CREATE_NO_WINDOW` when `DETACHED_PROCESS` is set, so `uv.exe` had no console and its child `python.exe` opened a visible one. Closing it killed the helper.
- Mac from a terminal and Linux: the restart replaced the process in place (`exec`), so the helper stayed in the terminal's session and died when the terminal closed.

## Fix (helper version 22)
`restart_helper` in `laptop/helper.py` now has three paths:
- Windows: `CREATE_NO_WINDOW` only, with stdin, stdout and stderr to null. No window, same as the start-at-login entry.
- Mac under launchd (`XPC_SERVICE_NAME` equals the job label): `exec` in place, so launchd keeps watching the same process.
- Mac from a terminal and Linux: a new process in its own session with null stdio, so closing the terminal does not stop it.
If the new helper cannot be started it prints one fixed line and exits with 1 (launchd then restarts it).

## Known limit
The restart is done by the running (old) helper, so the update from 21 to 22 still uses the old restart and can show one window. Minimize it instead of closing it; the next login starts Nyro hidden. Updates after 22 are clean.

## Verification
- `laptop.test_updater`, `test_helper`, `test_helper_scan`, `test_sender`: run with the project Python; new tests cover the hidden Windows flags, launchd in place, terminal detach and a failed start. Fakes only.
- Not verified: a real Windows PC, a real launchd service (`XPC_SERVICE_NAME` is assumed to equal the label), a real Terminal close on a Mac.
