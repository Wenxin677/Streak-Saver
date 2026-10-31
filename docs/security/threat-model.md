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

Accepted risk: TikTok may limit or ban an account that is automated (see ADR-0001). The saved session on the server is a high-value secret; use a strong password and keep `FIELD_ENCRYPTION_KEY` separate from the database.
