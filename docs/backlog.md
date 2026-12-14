# Backlog

| Item | Trigger |
|---|---|
| Message history per chat (read bodies, not only the last line) | A need to react to what a contact wrote |
| Several send times a day or per-chat messages | A streak needs more than one message |
| Sticker choice (not just the first one) | Owner wants a specific sticker |
| Check `MESSAGE_ITEM`, `CHAT_LIST` and `CHAT_PROFILE_LINK` in `selectors.py` against the live page | The first real Connect and send |
| A virtualized chat list (rows removed as they scroll away) | Chats missing below the first screen after a real check |
| Chats beyond `MAX_CHATS` (200) lose their streak count after a check | An account with more than 200 chats |
| The send settings form says "Pick an emoji." for any invalid field, also a bad time zone | Next change to `streaks/views.py` |
| Khmer translation and a Get started checklist (as in the sister project) | After this batch is merged: both touch most templates |
| Detect group chats from the page instead of by hand | The first real check shows what a group row looks like (Connect on the laptop) |
| Grow a typed streak by one for each day a send goes through (it goes stale now) | The owner reports numbers drifting from TikTok's |
| Drop the unused `SendRun` table and `Schedule.enabled`, `send_time`, `last_done_day` (leftovers of ADR-0010) | The next schema change, with the owner's OK |
| Remove `cryptography` from `pyproject.toml` / `uv.lock` and move the Dockerfile off the Playwright image (the server runs no browser now) | A lock update can be run with network access, with the owner's OK |
| A schedule that sends without a button press | The owner wants it; it would have to run on the laptop (the helper at a set time), since the server holds no TikTok login |
| Remove `TIKTOK_ADAPTER: fake` from `.github/workflows/ci.yml` (no longer read) | The next CI change, with the owner's OK |
| Fix the number keys (`NAME_KEYS`, `UID_KEYS` in `laptop/scan.py`) from a real shape file | The first real Connect with `NYRO_SHAPE_FILE` set |
| Check `OWN_PROFILE_LINK` and `READ_ME` in `inbox/adapters/selectors.py` against the live page (the signed-in @name) | The first real read (Connect or the automatic read) |
| A `not_found_at` skip state: a streak chat Nyro cannot find is looked for on every send | The owner reports a chat that is searched for on every send, and approves a schema change |
| A scan that runs while the page reloads is not picked up again on the dashboard | The owner reports a missed read |
| Show the TikTok @name in the header or the profile dialog | The owner asks for it |
| The "Possible match" lines in the chat-not-found pop-up do not name the missing chat when several are missing | The owner reports confusion about which chat a match belongs to |
| Profile card account switch without a reload (it still reloads the page; the dashboard Accounts box and the Streaks tabs already switch inline, `assets/js/account-switch.js`) | The owner finds the reload on the profile card annoying, or the card is next touched |
| Several windows per account (chunked send): not built, owner decision 2026-12-14 ([ADR-0019](decisions/ADR-0019-send-two-accounts-together.md)); it raises one account's send rate 2-3 times | The owner accepts a 2-3x per-account send rate after the send times (`stats.times`) show per-chat waits dominate, and tests on an account they can afford to lose |
| A button for the Send all together off switch (today only `localStorage` `nyroRunTogether` = `"off"`) | The dashboard controls are next touched, or the owner asks |
| `services.account_named_in` quietly falls back to the active account when the `account` id in a send log or import is not the owner's (for example an account removed during a run); answer 400 instead | The owner approves the changed answer of `POST /inbox/sends/` and `POST /inbox/import/` |
