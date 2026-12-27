# A send survives a browser error, keeps its log, and waits less
- Date: 2026-12-27
- Type: fix
- Related: ADR-0020

## Problem
- A browser error outside the per-chat step (reading or scrolling the list, a crashed tab) ended the whole run.
- The page posted the send log once and ignored a failure, so chats that were sent could not show as sent.
- After an emoji send with no new message counted, the helper waited 6 s per chat.

## Approach (and alternatives rejected)
- `sender.send_on_page` loads the Messages page again, at most 2 times per run, and the pass starts again from the top with the same list of chats still to send. A tab that cannot load is replaced by a new one in the same window (the warm window is told, `WarmWindow.use_page`). A closed tab or window still ends the run; Stop is honoured; a sign-out found while loading keeps the sends and reports `problem_kind` `signin`. A chat already sent, or possibly sent, is never put back (ADR-0020).
- The page tries the send log again after 1, 3 and 9 s on a network error or 5xx. A refusal, or a reply that is not JSON, is not tried again. Either way the owner is told when it was not saved.
- After Enter the box is checked first. Text left after `STEP_WAIT_MS` is still a failure (a shorter wait could call a slow send unsent and send a second flame). With an empty box the message count is waited for 1 s only. The sticker path is unchanged.
- Rejected: a new run after a crash (would not know what was sent); making the server drop repeated logs (not needed for the streak count, see Follow-ups).

## Files touched
`laptop/sender.py`, `laptop/helper.py` (version 39), `laptop/warm.py`, `assets/js/send-all.js`, `assets/js/laptop.js`, tests.

## Verification (commands run + results)
- `uv run ruff check .`, `uv run ruff format --check .`: pass.
- `uv run python manage.py test`: 1307 tests, 9 failures, all in the laptop tests (stubs of `send_loop` without the new `recover` argument, and the version number 38); after updating them, `manage.py test laptop`: 535 tests, all passed. The other tests passed in the full run.
- Unverified against the real site and real laptops: that a new tab in the hidden window behaves like the first one.

## Follow-ups
- The server writes a `Send` row for every post. If a post was saved but its reply was lost, the new try adds duplicate rows; the streak still counts once per day. For a failed chat, those repeated rows can also raise a false "Couldn't send 3 times today" alert (follow-up: ignore repeats on the server by run id).
- A page reload by the owner while the log is being retried still loses it.
