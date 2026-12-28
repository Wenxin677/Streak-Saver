# Send all goes on after six more interruptions
- Date: 2026-12-28
- Type: fix
- Related: ADR-0018, ADR-0020

## Problem
The owner saw a run end with "Stopped after 5 tries in a row failed". Tests showed six ways a run could still end early:
- A short internet drop used both page reloads at once.
- 5 failed tries in a row ended the run without loading the page again.
- The page stopped a run after 60 s plus 20 s per chat, even while it was working.
- 3 `/status` calls with no answer gave the run up, and its send log was never posted.
- One failed request for the next account's chat list paused Send all.
- A send log request with no answer left the button busy for good.

## Approach (and alternatives rejected)
- `sender.send_on_page`: within one reload, loading is tried again after 5, 15 and 30 s (Stop is honoured while waiting).
- After 5 failed tries in a row the Messages page is loaded again, once per run, and the chats of those tries are tried again (nothing was sent to them, so ADR-0020 holds). It uses one of the 2 reloads. A second 5 in a row ends the run as before.
- `send-all.js` stops a run only after 10 minutes with no chat finished. A gap of over 3 minutes between two looks counts as sleep, not as time without progress. The run is given up after 30 unanswered `/status` calls (a minute or more).
- `run-all.js` tries the chat list again after 1, 3 and 9 s on a network error, a 5xx or 60 s with no answer. `postSends` gives a request up after 60 s and tries again as for a network error.
- Unchanged by the owner's decision: Send all starts from the first chat. A closed TikTok window still ends the run.
- Rejected: no time limit at all (a hung helper would leave the button busy for good).

## Files touched
`laptop/sender.py`, `laptop/helper.py` (version 40), `assets/js/send-all.js`, `assets/js/run-all.js`, tests (`streaks/tests/test_send_interruptions.py` is new).

## Verification (commands run + results)
- `uv run ruff check .`: pass. See the pull request for the test runs.
- Unverified against real TikTok and a real laptop. Why TikTok stopped opening chats is not known.

## Follow-ups
- A send log tried again after a lost reply can add duplicate `Send` rows (already noted on 2026-12-27); a timeout makes this a little more likely.
- A helper that is gone for good after sending still loses that run's log.
