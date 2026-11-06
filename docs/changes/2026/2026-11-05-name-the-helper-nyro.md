# The laptop helper is called Nyro
- Date: 2026-11-05
- Type: change
- Related: [laptop bot](../../architecture/components/laptop-bot.md)

## Problem
The app on the owner's laptop had no name. The site called it "the helper" or "the laptop helper", and the first Settings section was a generic "Start here".

## Approach (and alternatives rejected)
- Every text the owner sees says **Nyro** instead of "the helper": the Settings page (`templates/inbox/connection.html`), the messages in `assets/js/laptop.js`, `send-all.js` and `autoread.js`, the laptop's Allow prompt title (was "Streak Saver"), the helper's own messages (`laptop/helper.py`, `laptop/scan.py`), the installer messages (`inbox/laptop_install.py`) and `laptop/start-helper.*`.
- The first Settings section, its nav link and every "in Start here" pointer are now **Download Nyro**. Buttons: Check Nyro, Check and update Nyro, Close Nyro; the token field is "Nyro token".
- Kept as is: file names (`laptop/helper.py`, `start-helper.*`, "Streak Saver Setup"), the start-at-login entry (`com.streaksaver.helper`, `StreakSaverHelper.vbs`), the `localStorage` key `laptopHelperToken`, `LAPTOP_HELPER_PORT`, the `helper-*` element ids and code names. Renaming them would break pairing for installed copies and force a reinstall, and nothing shows them to the owner.
- `HELPER_VERSION` is not bumped: only message text changed on the laptop side, so the site does not ask for an update. An installed copy shows the new prompt title and messages after its next update.
- After merging the one-click update and guided setup from `main`, their new texts were renamed too: Update Nyro now, the setup box, the update messages in `laptop/updater.py` and the uv notice in the installer. `inbox/tests/test_laptop_install.py` and `laptop/test_updater.py` now expect the new wording.
- Older change notes keep the old wording; they record what was true then.

## Files touched
`templates/inbox/connection.html`, `assets/js/laptop.js`, `assets/js/send-all.js`, `assets/js/autoread.js`, `laptop/helper.py`, `laptop/scan.py`, `laptop/start-helper.bat`, `laptop/start-helper.command`, `laptop/updater.py`, `inbox/laptop_install.py`, `inbox/tests/test_laptop_install.py`, `laptop/test_updater.py`, `README.md`, docs.

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test`: 376 tests OK. `uv run ruff check .` and `ruff format --check .`: clean.
- `laptop.test_helper_scan` on its own: OK. Run together with `laptop.test_helper`, `test_scan`, `test_sender` and `test_streak_bot` in one `unittest` call, `test_scan_returns_the_chats_when_done` fails (an extra `stats` key leaks in from another module). The same failure happens on the commit before this change, so it is an existing test-order problem, not caused by the rename.
- Not verified: the renamed Settings page and Allow prompt on a real laptop.
