# Instant dashboard answers

The dashboard's "Same person?" and "New chats" buttons took about 5 seconds: each
was a form post, a redirect and a reload against a database that is slow to reach.

- `assets/js/answers.js` takes the card away on click and saves in the
  background with `keepalive`. If the save fails (network, error status, signed
  out, suggestion gone) the card returns with an error toast.
- `mark_streak`, `confirm_rename` and `dismiss_rename` answer a request carrying
  `X-Background: 1` with 204 (409 for a gone suggestion). Without the header
  nothing changes, so the forms still work without JavaScript.
- A background request names the account its card belongs to, and does not write
  the session back, so the save itself does not undo an account switch made while
  it was running.
- After the last save, the page is fetched once when today's figures or the
  "more" list changed, and only those parts are replaced.
