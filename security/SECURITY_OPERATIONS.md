# Security operations

Runbook for the owner. Never paste secret values into the repository, an issue, a chat
or a log. Dashboard steps at Render, Neon, Telegram and GitHub were not verified from
this repository. Related: [THREAT_MODEL.md](THREAT_MODEL.md),
[DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md).

## Maintenance

| When | Do |
|---|---|
| Monthly, and before a release | run the commands in [DEPENDENCY_AUDIT.md](DEPENDENCY_AUDIT.md#commands) and record the result there |
| On a Django security release | upgrade (`uv lock --upgrade-package django`), test, deploy |
| Monthly | check for a pillow fix, htmx advisories and new base-image and uv tags |
| Quarterly | check MFA on GitHub, Render, Neon and Telegram; review admin users; confirm a backup restores |

CI runs no dependency scan, so nothing reminds you.

## What to watch (Render logs)

The app logs to the console at INFO (`config/settings.py`, `LOGGING`).

| Signal | Meaning |
|---|---|
| `Log-in locked for 15 minutes after 10 failures` (`accounts/throttle.py`) | password guessing. The username is deliberately not logged |
| `Forbidden`, CSRF warnings, repeated `Not Found` | probing |
| `Internal Server Error` | a fault; read the traceback |
| `DisallowedHost` | requests with another host name; frequent from scanners |
| `Telegram alert failed: <error class>` | wrong or revoked token, or Telegram unreachable |

Gunicorn is started without an access log (`Dockerfile`), so successful log-ins and
normal requests are not logged by the app. What Render records itself and how long it
keeps logs: UNVERIFIED.

On the laptop, `helper.log` (macOS, in the helper config folder) can contain tracebacks.
Read it before sharing it.

## Incident response

1. **Contain.** Suspend the Render service if the site or its secrets are suspect. On the
   laptop, Quit the helper (or run `uninstall`, below) so nothing can drive it. While the
   site is suspect, do not press "Update Nyro now".
2. **Preserve evidence.** Note times and what you saw. Save the Render logs, `helper.log`
   and `git log` to a private place outside the repository. Do not copy environment
   values, tokens, cookies, the TikTok profile folder or contact data into notes.
3. **Rotate** what may be exposed (next section). Do it from a machine you trust.
4. **Recover.** Check GitHub `main` for commits you did not make. Redeploy a known good
   commit. Check the admin for unknown users (deleting a user also deletes all of their
   accounts, chats and send history). Reinstall the helper from the clean site. Confirm
   log-in, a chat read and one send.
5. **Record** what happened and what changed, without secrets, under `docs/failures/`.

## Credential rotation

### `SECRET_KEY`

Set a new random value in the Render environment group `streak-saver` and redeploy.
Generate one with:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Effect: every session is signed out and every `known_login` cookie becomes invalid, so
all browsers share the "unknown device" lock-out counter until the next successful
log-in. Passwords and stored data are unaffected. No fallback keys are configured.

### Database password (`DATABASE_URL`, `DATABASE_URL_UNPOOLED`)

1. Reset the role's password in Neon.
2. Update **both** variables in Render (pooled and direct addresses) and redeploy. The
   site fails until they match.
3. Update any local `.env` that held the old value.
4. If the old URL leaked, also rotate `SECRET_KEY`: a reader of the database had the
   session table.

### `TELEGRAM_BOT_TOKEN`

Revoke it with @BotFather, set the new token in Render, redeploy. Leaving either
`TELEGRAM_BOT_TOKEN` or `TELEGRAM_CHAT_ID` empty turns alerts off.

### Helper token

There is no reset command, and `uninstall` keeps the token. A new token is made only when
the file is missing (`laptop/helper.py`, `load_or_create_token`). In the installed folder
(`~/StreakSaverLaptop`, or `%LOCALAPPDATA%\StreakSaverLaptop`):

1. Stop the helper first, while it still knows the old token:
   `uv run --group laptop python laptop/helper.py uninstall`. Then confirm no helper is
   still running (a manually started one needs Quit or Ctrl+C).
2. Delete only the file `helper-token` in the helper config folder:
   `~/.config/streak-saver/` (or `$XDG_CONFIG_HOME/streak-saver/`) on macOS and Linux,
   `%APPDATA%\streak-saver\` on Windows. Do not delete the folder: it also holds the
   TikTok logins.
3. `uv run --group laptop python laptop/helper.py install --site <your site address>`
4. In every browser that used the old token, press **Forget** (Settings page), then pair
   again.

### Owner password

The app has no change or reset page. Options:

- **Admin**, only if the account is staff: `/admin/password_change/`.
- **A shell on the server**: `python manage.py changepassword <username>`. Whether the
  Render free plan offers shell access is UNVERIFIED.
- **Locally against production**, from a checkout of the deployed commit:

  > **Warning:** this connects your machine to the live database. Run only
  > `changepassword`. Do not run `flush`, `migrate`, `test`, `loaddata` or `shell`
  > commands that delete; they can destroy or alter production data.

  ```bash
  read -rs DATABASE_URL && export DATABASE_URL   # paste the direct URL; not echoed
  DEBUG=true uv run python manage.py changepassword <username>
  unset DATABASE_URL
  ```

A new password signs out other sessions of that user. It does not clear the
`known_login` cookie; rotate `SECRET_KEY` for that. Use at least 12 characters.

If there is no usable account, `createsuperuser` run the same way adds one (it is a new
user and does not see the old user's chats).

## Laptop lost or compromised

1. In TikTok on a trusted device, sign out other sessions and change the TikTok password.
2. On the site, change the owner password and rotate `SECRET_KEY`.
3. If you still have the laptop and it is clean: run `uninstall`, then delete the
   `tiktok-profile*` folders and `helper-token` in the helper config folder. This removes
   the saved TikTok logins; you will sign in again.
4. If it may hold malware, do not reuse it for this until it is wiped. The new install
   gets a new token.
5. Press **Forget** in browsers that paired with the old helper.

## Release checklist

- [ ] `uv run ruff check .` and `uv run ruff format --check .`
- [ ] `uv run python manage.py makemigrations --check --dry-run`
- [ ] `uv run python manage.py test` with Chromium installed (browser tests skip without it)
- [ ] Dependency audit run; results reviewed
- [ ] `uv run python manage.py check --deploy` with production-like settings and a
      throwaway key (`security.W021` is silenced on purpose)
- [ ] No secrets, contact data or screenshots in the diff
- [ ] Helper files changed: `HELPER_VERSION` bumped
- [ ] Migrations reviewed: they run at container start, on production
- [ ] Backup point noted before a migration
- [ ] After merge to `main` (which deploys): log-in page loads, logs are clean, one chat
      read works

## Backups and restore

The repository configures no backup. Neon history retention, point-in-time restore and
branching for this project are UNVERIFIED: check them in the Neon console and write down
the retention period.

- A manual dump, `pg_dump "$DATABASE_URL_UNPOOLED" -Fc -f <private path>`, only reads the
  database. The file holds contact data and sessions: encrypt it and keep it out of the
  repository.
- Restore into a **new** database or Neon branch first, check it, then point the two
  `DATABASE_URL` variables at it.

  > **Warning:** restoring over the production database (including `pg_restore --clean`
  > or a Neon in-place restore) deletes everything written since the backup.

- After a restore, rotate `SECRET_KEY` so restored sessions are not reused, and reset the
  owner password if the backup predates a change.
