# One-click laptop setup from the Settings page
- Date: 2026-11-04
- Type: feat
- Related: ADR-0007, ADR-0006, docs/architecture/components/laptop-bot.md, docs/security/threat-model.md (T18)

## Problem
"Cannot reach the helper" appeared because the installer lived in the project folder on the laptop; the owner had to get the folder, find the file and type the site address. The owner wanted the Run button to set the laptop up in one click.

## Approach (and alternatives rejected)
- `inbox/laptop_install.py` builds the helper zip and the Mac and Windows installer scripts; three views and URLs under `/inbox/laptop/` (`setup/<mac|windows>/`, `bundle.zip`, `install.sh`).
- Settings shows "Set up my Mac" and "Set up my Windows PC"; the "Cannot reach the helper" message points to them.
- The Mac script reads its answers from the keyboard when piped from curl, so the picture wizard still runs.
- Rejected: see ADR-0007.

## Files touched
`inbox/laptop_install.py`, `inbox/views.py`, `inbox/urls.py`, `templates/inbox/connection.html`, `assets/js/laptop.js`, `assets/css/app.css`, `inbox/tests/test_laptop_install.py`, `inbox/tests/test_manual_streaks.py`, docs.

## Verification (commands run + results)
- `ruff format` / `ruff check`: clean. `node --check assets/js/laptop.js`: ok.
- Tests: new `test_laptop_install` (bundle contents, executable bit, site and port in the scripts, injection attempts refused, login needed for the downloads, bundle public, 404 for an unknown system) and the updated Settings card test: pass.
- Smoke test on Linux against a local server: the generated `install.sh` downloaded the zip, unpacked it, `uv` installed the laptop packages, and `helper.py install` ran as far as its Mac/Windows-only check.
- Not verified: the installers on a real Mac or Windows PC, Gatekeeper and SmartScreen prompts, the zip's executable bit surviving a Mac unzip, Windows `curl.exe`/`tar` behaviour, the picture wizard when started by `curl | bash`, and the whole flow on the live site.

## Follow-ups
- Run it on a real Mac and Windows laptop.
- Offer to install `uv` (needs an owner decision, ADR-0006).
