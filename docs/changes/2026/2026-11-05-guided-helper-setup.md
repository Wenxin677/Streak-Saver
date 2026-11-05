# Guided helper setup: Mac line first, warning help, automatic detection
- Date: 2026-11-05
- Type: change
- Related: [ADR-0007](../../decisions/ADR-0007-downloadable-installer.md), [settings steps, help, update](2026-11-04-settings-steps-help-update.md), [laptop bot](../../architecture/components/laptop-bot.md)

## Problem
Setting up the helper meant: press Check helper, download a file, get past a Mac or Windows warning with no explanation, open it, then come back and press Check helper again. The `curl` line that avoids the Mac warning was hidden under "Having trouble?".

## Approach (and alternatives rejected)
- The setup box on Settings shows only the owner's system. On a Mac the `curl ... | bash` line comes first with a Copy button; the zip is the "prefer a file" fallback. On Windows there is one download button.
- The box says what the system's warning looks like and how to get past it (Mac: right-click, Open, Open again; Windows: "Windows protected your PC", More info, Run anyway).
- Starting the setup (Copy, or either download link) makes the page look for the helper every 3 seconds for 10 minutes (the length of the pairing window `helper.py install` opens). With no saved token it asks `GET /pair`, which answers silently only inside that window; with a token it asks `GET /status`. Once the helper answers and is the current version, the page saves the token, runs the normal check and says "Helper found. Next: press Connect in step 2." Any other answer from the helper stops the watch with "press Check helper", so it never stacks Allow prompts. No helper change, so the helper version is unchanged.
- Rejected: signing and notarising the installers (costs money, owner has not asked); installing `uv` for the owner (still ADR-0006 territory, a separate decision).

## Files touched
`templates/inbox/connection.html`, `assets/js/laptop.js`, `inbox/tests/test_laptop_install.py`, docs.

## Verification (commands run + results)
- `inbox.tests.test_laptop_install` and `inbox.tests.test_helper_update_notice`: 23 OK (new test: Mac line before the download, warning text, wait note). ruff check and format clean, `node --check` on the script clean.
- Driven once in headless Chromium against the live Django page with a fake helper (down, then up): Mac box shown and Windows hidden, Copy started the wait, the page paired and printed "Helper found" with version 9. That throwaway test was deleted.
- Not verified: a real Mac or Windows install, the real OS warnings and wording, and Private Network Access from the live https site to `127.0.0.1`. `uv` is still required first.
