# Buttons respond at once

After the dashboard answers, the other buttons that waited on the server still
showed nothing until the page came back (a post, a redirect and a reload).

- Streaks page: "Has a streak" / "Not a streak" and the "same chat?" buttons take
  the card or notice away on click and save behind it (`assets/js/answers.js`).
  A chat marked "Not a streak" leaves the Send now list at once. A failed save
  puts both back with an error toast.
- Dashboard: "Chat not found" Dismiss works the same way.
- Streaks page filters go through `assets/js/nav.js`: the pressed filter lights
  up and the progress bar shows, with no full page load.
- All chats Save (`assets/js/busy.js`) reads "Saving…" and says "Streaks saved."
  only once the server has. A refusal keeps the ticks and says why.
- Saving the send settings and adding, switching or removing an account only
  change the button's text ("Saving…", "Adding…"): the post is unchanged, so
  nothing claims success early.
- `edit_streaks` and `dismiss_not_found` answer a request carrying
  `X-Background: 1` with 204 (400 with the reason, 409 for a gone notice).
  Without the header nothing changes.

Time from the click to the first change on the page, with 1 s added to every
server request on a test copy: before, 1.7 s (filters) to 3.3 s; after, under
5 ms. The save itself takes as long as before.
