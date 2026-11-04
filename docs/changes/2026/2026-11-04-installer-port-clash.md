# Installer no longer crashes when another program holds the helper's port
- Date: 2026-11-04
- Type: fix
- Related: ADR-0006, ADR-0007, docs/architecture/components/laptop-bot.md, docs/security/threat-model.md (T17)

## Problem
On the owner's Windows PC the installer stopped with `BadStatusLine: {"ok": false, "error": "JSONDecodeError..."}`. Another program was listening on port 8765 and answered with text that is not HTTP. `stop_running_helper` assumed whatever was on the port was the helper, sent it the quit request (with the token) and did not catch the error.

## Approach (and alternatives rejected)
- `helper_is_ours(port, site)`: a tokenless preflight that only this helper answers correctly (204, the site as allowed origin, Allow-Private-Network). `stop_running_helper` sends the token only after that check, and catches HTTP errors too.
- `install` stops early with a plain message when the port is held by another program (before writing the start-at-login entry), and after starting waits up to 15 s for the helper to answer, else says how to see why.
- Default port moved from 8765 (a very common port) to 18765 in the helper, the site setting `LAPTOP_HELPER_PORT`, the installers and the Settings page. A site that set `LAPTOP_HELPER_PORT` itself keeps its value.
- Rejected: picking a free port automatically (the site's CSP names one port), and killing whatever holds the port.

## Files touched
`laptop/helper.py`, `laptop/test_helper.py`, `config/settings.py`, `inbox/views.py`, `inbox/laptop_install.py`, `inbox/tests/test_manual_streaks.py`, docs.

## Verification (commands run + results)
- `ruff format` / `ruff check`: clean. Full suite: 337 tests OK.
- New tests: another program is not taken for the helper, the token is never sent to it, the real helper is recognised, a closed port is not.
- Reproduced on Linux: a stand-in program on the port answered with non-HTTP text; `helper.py install` now exits 2 with the port message and no traceback.
- Not verified: the fixed installer on the owner's Windows PC.

## Follow-ups
- Run the installer again on the real PC; if the helper then fails to start, the window says how to see why.
