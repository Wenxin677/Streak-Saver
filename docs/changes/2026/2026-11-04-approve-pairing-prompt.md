# Connect shows an Allow prompt on the laptop
- Date: 2026-11-04
- Type: feat
- Related: ADR-0008, ADR-0006, docs/security/threat-model.md (T17)

## Problem
After the installer's 10-minute pairing window was used or expired, Settings said "not paired" and told the owner to run a terminal command.

## Approach (and alternatives rejected)
`HelperCore` gets `pair_approve`; `ask_owner` shows the prompt (Windows message box, Mac dialog). The page waits up to 75 s on Connect and only auto-checks on load when it holds the token. Rejected: see ADR-0008.

## Files touched
`laptop/helper.py`, `laptop/test_helper.py`, `assets/js/laptop.js`, docs.

## Verification (commands run + results)
- ruff clean; `node --check` ok; full suite 345 tests OK (new: allow, refusal and cooldown, one prompt at a time, open window needs no prompt, forged requests never prompt, Mac script and Don't-allow default, prompt text cannot be broken out of).
- Headless Chromium against the real page and helper with only the OS dialog replaced: Allow pairs and proceeds, Don't allow shows the new message, one prompt each, nothing on page load.
- Not verified: the real Windows message box and Mac dialog (focus, appearing in front of the browser, macOS permission to run osascript).

## Follow-ups
- Try Connect on the real PC and a Mac.
