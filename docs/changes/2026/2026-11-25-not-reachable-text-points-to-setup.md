# Not-reachable text points to the setup
- Date: 2026-11-25
- Type: fix
- Related: [update restart fix](2026-11-18-update-restart-keeps-helper-running.md)

## Problem
When Nyro stopped (for example after the 21 to 22 update, whose restart still used the old window-opening code), Settings said Nyro was "not set up on this laptop yet" and offered a run-by-hand `uv run` line. That line keeps Nyro inside a terminal, so closing the terminal stopped Nyro again.

## Change
`assets/js/laptop.js` only, text only: the unreachable message says Nyro is not running, points to the setup (which starts Nyro hidden and at every login and keeps the settings) or signing out and back in, and no longer shows the run-by-hand line. The `data-start` attribute stays in the page, unused by the script.

## Verification
- `node --check assets/js/laptop.js`; `inbox` tests (248) OK.
- Separate real-process check on Linux: after a real self-update the new helper runs in its own session with no terminal and keeps answering after the old session is hung up. Not tested on Windows or a Mac.
- Page text not looked at in a browser.
