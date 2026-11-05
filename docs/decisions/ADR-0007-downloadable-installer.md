# ADR-0007: The Settings page hands out the installer
- Status: accepted
- Date: 2026-11-04

## Context
ADR-0006 needed the owner to have the project folder on the laptop (`git pull`, find `laptop/install.command`, type the site address). The owner wants one click. A web page cannot start programs, so one file must still be opened on the laptop; the goal is to make it the only step.

## Decision
- The site serves, from `inbox/laptop_install.py`: a zip of the helper (`laptop/helper.py`, `streak_bot.py`, `__init__.py`, and a generated `pyproject.toml` that holds only the laptop packages read from the real one), a Mac installer, and a Windows installer. The site address is written into each script; it must be a plain `http(s)://host[:port]` origin, otherwise the script is refused.
- The installers download the zip, unpack it into `~/StreakSaverLaptop` (Mac) or `%LOCALAPPDATA%\StreakSaverLaptop` (Windows), and run `helper.py install --site <site>` (ADR-0006). Pictures in `laptop/images/` survive an update.
- Settings page: "Set up my Mac" (a zip holding the `.command`, marked executable because a bare download is not) and "Set up my Windows PC" (a `.bat`). Both need a login. A `curl ... | bash` line is shown as a Mac fallback that avoids the "downloaded file" prompt.
- `bundle.zip` and `install.sh` are public: the laptop fetches them with no session. They hold source code and the site address only.

## Alternatives considered
- Installing straight from the web page (a custom URL scheme or a browser extension): still needs an install, and any page could trigger it. Rejected.
- Pulling the GitHub repository from the installer: needs `git` and repository access on the laptop. Rejected.
- Embedding the zip inside the Windows `.bat`: one download, but a base64 payload that is hard to read and review. Rejected.
- Installing `uv` for the owner: runs downloaded code unasked (ADR-0006). Still rejected; the installer says what is missing.

## Consequences
- Good: the laptop needs no project folder; clicking the button, opening the file once, and pressing Connect is the whole setup. Re-running updates the helper.
- Bad: Mac Gatekeeper and Windows SmartScreen still warn about a downloaded script once.
- Bad: `uv` must already be installed (amended by [ADR-0011](ADR-0011-offer-uv-install.md): the installer now offers to install it after a yes).
- Bad: anyone can download the helper's source (T18); it holds no secret.
