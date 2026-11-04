# ADR-0008: Connect asks for approval on the laptop
- Status: accepted
- Date: 2026-11-04

## Context
ADR-0006 handed the token to the page only inside a 10-minute window opened by `install` or `pair`. Once the window was used or had expired, the page said "not paired" and the owner had to open a terminal and run `helper.py pair`. The owner wants to press Connect and approve on the laptop, nothing more.

## Decision
- `GET /pair` still returns the token inside an open window. Without a window the helper shows an Allow / Don't allow prompt on the laptop (a message box on Windows, an `osascript` dialog on Mac) and returns the token only on Allow. Default button is Don't allow; any other system, a missing tool, a timeout or an error counts as no.
- The same Origin, loopback Host and GET-only checks come first, so a forged request never reaches the prompt. One prompt at a time; after a no or a timeout the next prompt waits 20 seconds.
- The page asks only when the owner presses Connect (it checks by itself on load only when it already holds the token), and waits up to 75 seconds for the answer.

## Alternatives considered
- A longer or permanent pairing window: a local program could take the token any time. Rejected (ADR-0006).
- A prompt on every page load: unexpected prompts teach people to click Allow. Rejected.
- A pairing code typed by the owner: more steps than the owner wants. Rejected.

## Consequences
- Good: re-pairing (new browser, cleared site data, expired window) is Connect plus Allow.
- Bad: a Windows message box has no timeout of its own; if ignored it stays until answered and blocks new prompts, while the page gives up after 75 seconds and asks the owner to press Connect again.
- Bad: an XSS on the site could press Connect and then rely on the owner clicking Allow. Accepted (T17); the prompt says to allow only after pressing Connect.
