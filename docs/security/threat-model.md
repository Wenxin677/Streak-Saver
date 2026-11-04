# Threat model (short)

Assets: the saved TikTok session (as strong as the password), the TikTok account itself, the user's login.

| # | Threat | Mitigation | Test |
|---|---|---|---|
| T1 | Stored session stolen from the database | Fernet-encrypted; the key is an env var; admin hides the field | `inbox/tests/test_services.py` (stored encrypted) |
| T2 | Session file committed or shown | `.gitignore`, `.dockerignore`, file written mode 600, never rendered or logged | review |
| T3 | Wrong or hostile file uploaded as a session | Must parse as Playwright state with a `tiktok.com` `sessionid` cookie; 1 MB cap | `test_a_file_that_is_not_a_tiktok_session_is_refused` |
| T4 | Another user reads someone's chats | Every query goes through the user's own account | `test_another_users_chats_are_never_shown` |
| T5 | Password guessing | 10 failures lock a username for 15 minutes, with a known-device cookie | `accounts/tests/test_accounts.py` |
| T6 | Strangers sign up and use the worker | Sign-up closed after the first account | `test_signup_closes_after_the_first_account` |
| T7 | A contact fakes a streak by typing a flame and number | Badge read from its own element, never from name or message text | `test_browser_page.py`, `test_streak.py` |
| T8 | Spam: repeated sends in one day | One success per chat per day, 3 failures cap, lock per account, pause between sends | `streaks/tests/test_services.py` |
| T9 | Without an encryption key a session is stored in clear | Saving is refused without `FIELD_ENCRYPTION_KEY` | `test_without_an_encryption_key_nothing_is_saved` |
| T10 | Pasted cookie: phishing the owner into pasting it on a fake site, shoulder surfing, or the value leaking through logs, messages, history or caches | Page text says to paste only on this site; password-type box with `autocomplete="off"`, never re-rendered (`render_value=False`), emptied after every try; value excluded from error reports (`sensitive_post_parameters`), never logged or put in a message; only the last four characters are shown; `Cache-Control: no-store`; POST, CSRF and login only; stored encrypted; Disconnect deletes it | `inbox/tests/test_connect_view.py` (never echoed, not logged, stored encrypted, no-store, other user untouched), `inbox/tests/test_cookies.py` (errors never repeat the paste) |
| T11 | Anyone calls the cron endpoint to trigger sends or load | `POST /streaks/cron/run/` needs `Authorization: Bearer <CRON_SECRET>` (32+ characters, constant-time compare); 404 when unset; empty 403; no account data in replies; one run at a time (`cron-run` lock); `run_all` still allows one send per chat per day. A leaked secret can only start a rule-bound run | `streaks/tests/test_cron.py` |
| T12 | Telegram alerts leak data or the bot token | Opt-in (both env vars set); only contact display names and user-safe errors are sent; the token is env-only, never logged (only the exception class is); sent on commit, at most once per kind per day | `streaks/tests/test_alerts.py` |
| T13 | The service worker keeps a signed-in page, or a pause toggles someone else's chat | The worker stores only `/static/` files and the public offline page; navigations are network-only; POST and htmx requests are never handled. `toggle_pause` looks the chat up through the user's own account (404 otherwise) | `accounts/tests/test_pwa.py`, `streaks/tests/test_pause.py` |
| T14 | The dry run in Test connection sends something | `probe()` opens a chat and looks for the box and the sticker button; it never clicks the button, types or presses Enter; it runs under the per-account send lock | `inbox/tests/test_check_dry_run.py` |
| T15 | The Set streaks page changes someone else's chats, or bad input corrupts them | Login required; only `account.conversations` of the signed-in user are read and written (other pks in the POST are ignored); days must be ASCII digits, at most 4, else nothing is saved; CSRF on the form | `inbox/tests/test_manual_streaks.py` (another user untouched, bad numbers save nothing, login required) |
| T16 | A website or local process abuses the laptop helper to click, steals its token, or rebinds DNS to reach it | Listens on `127.0.0.1` only. Every request needs the exact `--site` Origin (missing refused), `Host` equal to `127.0.0.1:<port>` or `localhost:<port>` (rebinding fails: the attacker's host name differs), and the token (constant-time compare, empty 403 otherwise). The preflight is answered for that origin alone. One run at a time, 1 KB body cap, `dry_run` must be explicit, replies are fixed text (no exception text). Token file mode 600, shown once, never logged; the page keeps it only in `localStorage`, with a Forget button. Pyautogui fail-safe (mouse into a corner) still stops a run | `laptop/test_helper.py` (auth, origin, host, preflight, busy, body cap, token file), `inbox/tests/test_manual_streaks.py::LaptopHelperCardTests` |
| T17 | The no-token `/pair` route hands the helper token to the wrong party | Only `GET /pair`, only with the exact site Origin and a loopback Host, only after `install`/`pair` armed a mode-600 `helper-pair` file, once, within 10 minutes (the file is deleted on first use, even if expired); everything else still needs the bearer token. The token is never in a URL, log or terminal | `laptop/test_helper.py::PairingTests` |

Accepted risk: with Telegram alerts on, contact display names are sent to Telegram.

Accepted risk: TikTok may limit or ban an account that is automated (see ADR-0001). The saved session on the server is a high-value secret; use a strong password and keep `FIELD_ENCRYPTION_KEY` separate from the database.

`/stop` and `/quit` sit behind the same checks; the worst a forged call could do is end a run or the helper, never click.

Accepted risk: a program running as the same user on the laptop can read the helper's token file and start a run. It could also click by itself, so the helper adds nothing to what that program can already do. A page that someone has tricked the owner into pasting the token into, or an XSS on this site, could also start a run; both need the page origin or the token, and the run is still bound to the stickers the owner cut and the pyautogui fail-safe.
