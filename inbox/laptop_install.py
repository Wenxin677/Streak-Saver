"""What the Settings page hands to the owner so a laptop can set itself up.

The laptop needs three things the site can supply as downloads: the helper's
code (a zip), and a small installer script per system that fetches the zip,
unpacks it into a folder of its own, and runs `helper.py install`. Nothing here
holds a secret; the site address is the only value written into a script.
"""

import io
import re
import stat
import tomllib
import zipfile
from functools import lru_cache
from pathlib import Path

from django.conf import settings

BASE = Path(settings.BASE_DIR)
# Only these files go to the laptop. Never laptop/images (they may show names).
# (file in the project, name in the zip). The chat reader needs TikTok's page
# names, so selectors.py goes along under a name of its own.
BUNDLE_FILES = (
    ("laptop/__init__.py", "laptop/__init__.py"),
    ("laptop/helper.py", "laptop/helper.py"),
    ("laptop/scan.py", "laptop/scan.py"),
    ("laptop/sender.py", "laptop/sender.py"),
    ("laptop/streak_bot.py", "laptop/streak_bot.py"),
    ("laptop/updater.py", "laptop/updater.py"),
    ("laptop/warm.py", "laptop/warm.py"),
    ("inbox/adapters/selectors.py", "laptop/tiktok_selectors.py"),
)
# The script goes into a shell, so the address must be a plain origin.
_SITE = re.compile(r"^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?$")

# uv's own installers. Run only after the owner answers yes (ADR-0011).
UV_SH = "https://astral.sh/uv/install.sh"
UV_PS1 = "https://astral.sh/uv/install.ps1"

MAC_NAME = "Streak Saver Setup.command"
WINDOWS_NAME = "StreakSaverSetup.bat"


def check_site(site):
    if not _SITE.fullmatch(site):
        raise ValueError("The site address is not a plain https://host origin.")
    return site


@lru_cache(maxsize=1)
def helper_version():
    """The version number in the helper the site hands out (laptop/helper.py)."""
    text = (BASE / "laptop/helper.py").read_text(encoding="utf-8")
    return int(re.search(r"^HELPER_VERSION = (\d+)$", text, re.MULTILINE).group(1))


def _port_args(port):
    return "" if port == 18765 else f" --port {int(port)}"


@lru_cache(maxsize=1)
def bundle_zip():
    """The helper's code plus a pyproject that holds only the laptop packages."""
    project = tomllib.loads((BASE / "pyproject.toml").read_text(encoding="utf-8"))
    packages = project["dependency-groups"]["laptop"]
    group = ",\n".join(f'    "{name}"' for name in packages)
    pyproject = (
        "[project]\n"
        'name = "streak-saver-laptop"\n'
        'version = "0.1.0"\n'
        f'requires-python = "{project["project"]["requires-python"]}"\n'
        "dependencies = []\n\n"
        "[tool.uv]\npackage = false\n\n"
        f"[dependency-groups]\nlaptop = [\n{group},\n]\n"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("pyproject.toml", pyproject)
        for source, name in BUNDLE_FILES:
            archive.write(BASE / source, name)
    return buffer.getvalue()


def mac_script(site, port=18765):
    check_site(site)
    return f"""#!/bin/bash
# Streak Saver laptop setup. Safe to run again: it updates Nyro.
[ -t 0 ] || exec </dev/tty  # piped from curl: read answers from the keyboard
SITE="{site}"
DEST="$HOME/StreakSaverLaptop"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
fail() {{ echo; echo "$1"; read -r -p "Press Enter to close. " _; exit 1; }}
if ! command -v uv >/dev/null 2>&1; then
  echo "Nyro needs uv, a free tool from Astral, and it is not installed."
  echo "I can install it with uv's own installer:"
  echo "  curl -LsSf {UV_SH} | sh"
  read -r -p "Install uv now? [y/N] " ANSWER
  case "$ANSWER" in
    [yY]*) curl -LsSf {UV_SH} | sh || fail "The uv installer did not finish." ;;
    *) fail "Setup needs uv. See https://docs.astral.sh/uv/ and run this again." ;;
  esac
  command -v uv >/dev/null 2>&1 || \\
    fail "uv was installed but not found. Close this window and run setup again."
fi
TMP="$(mktemp -d)" || fail "Could not make a temporary folder."
curl -fsSL "$SITE/inbox/laptop/bundle.zip" -o "$TMP/bundle.zip" || \\
  fail "Could not download Nyro from $SITE."
mkdir -p "$DEST" && unzip -oq "$TMP/bundle.zip" -d "$DEST" || \\
  fail "Could not unpack Nyro into $DEST."
rm -rf "$TMP"
cd "$DEST" || fail "Could not open $DEST."
uv run --group laptop python laptop/helper.py install --site "$SITE"{_port_args(port)}
read -r -p "Press Enter to close. " _
"""


def windows_script(site, port=18765):
    check_site(site)
    return (
        "@echo off\r\n"
        "rem Streak Saver laptop setup. Safe to run again: it updates Nyro.\r\n"
        f'set "SITE={site}"\r\n'
        'set "DEST=%LOCALAPPDATA%\\StreakSaverLaptop"\r\n'
        'set "ZIP=%TEMP%\\streak-saver-laptop.zip"\r\n'
        'set "PATH=%USERPROFILE%\\.local\\bin;%PATH%"\r\n'
        "where uv >nul 2>nul\r\n"
        "if not errorlevel 1 goto haveuv\r\n"
        "echo Nyro needs uv, a free tool from Astral. It is not installed.\r\n"
        "echo I can install it with uv's own installer:\r\n"
        f'echo   powershell -ExecutionPolicy ByPass -c "irm {UV_PS1} ^| iex"\r\n'
        'set /p "ANSWER=Install uv now? [y/N] "\r\n'
        'if /i not "%ANSWER%"=="y" goto nouv\r\n'
        "powershell -NoProfile -ExecutionPolicy ByPass -Command "
        f'"irm {UV_PS1} | iex"\r\n'
        "where uv >nul 2>nul\r\n"
        "if errorlevel 1 goto nouv\r\n"
        ":haveuv\r\n"
        'if not exist "%DEST%" mkdir "%DEST%"\r\n'
        'curl.exe -fsSL "%SITE%/inbox/laptop/bundle.zip" -o "%ZIP%"\r\n'
        "if errorlevel 1 goto fail\r\n"
        'tar -xf "%ZIP%" -C "%DEST%"\r\n'
        "if errorlevel 1 goto fail\r\n"
        'del "%ZIP%"\r\n'
        'cd /d "%DEST%"\r\n'
        "uv run --group laptop python laptop/helper.py install "
        f'--site "%SITE%"{_port_args(port)}\r\n'
        "pause\r\n"
        "exit /b 0\r\n"
        ":nouv\r\n"
        "echo Setup needs uv. See https://docs.astral.sh/uv/ and run this again.\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
        ":fail\r\n"
        "echo Could not download or unpack Nyro from %SITE%.\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
    )


def mac_zip(site, port=18765):
    """The Mac script inside a zip, marked executable so a double-click runs it.

    A bare downloaded .command file has no execute permission.
    """
    info = zipfile.ZipInfo(MAC_NAME)
    info.external_attr = (stat.S_IFREG | 0o755) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(info, mac_script(site, port))
    return buffer.getvalue()
