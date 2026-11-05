"""Replace the helper's own code with the newest copy from the site (ADR-0012).

The Settings page's "Update helper now" button asks the running helper to call
`apply`. Nothing is taken from the request: the source is only the site address
the helper was installed with. The order is the safety:

1. download the bundle (size cap, same-origin redirects only, a timeout);
2. check the zip (known file names only, size caps, a higher HELPER_VERSION);
3. unpack it into a staging folder and start that code once in a separate
   process (import, make a server on a free port, report its version);
4. only then swap the files in, keeping the old ones, and put them back if the
   swap itself fails.

Every message in `UpdateError` is fixed text that is safe to show the owner.
"""

import http.client
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

BUNDLE_PATH = "/inbox/laptop/bundle.zip"
MAX_ZIP = 5 * 1024 * 1024
MAX_UNPACKED = 10 * 1024 * 1024
MAX_FILES = 30
FETCH_SECONDS = 20
SELFTEST_SECONDS = 30
# Only these names are ever written: the project file and plain modules in laptop/.
# Never a folder, so the pictures in laptop/images are untouched.
_NAME = re.compile(r"pyproject\.toml|laptop/__init__\.py|laptop/[a-z][a-z_]*\.py")
REQUIRED = ("pyproject.toml", "laptop/__init__.py", "laptop/helper.py")
# Only a folder made by the installer may be replaced, never a project checkout.
INSTALLED_MARK = 'name = "streak-saver-laptop"'
_VERSION = re.compile(r"^HELPER_VERSION = (\d+)$", re.MULTILINE)
STAGING = ".update-new"
BACKUP = ".update-old"

# Run in the staged copy by a separate interpreter (-I, so nothing else is on the path).
SELFTEST_CODE = """
import sys
sys.path.insert(0, sys.argv[1])
from laptop import helper
core = helper.HelperCore(
    token="s" * 32, site="https://example.com", images=sys.argv[1],
    run_bot=None, port=0,
)
helper.make_server(core, 0).server_close()
print(helper.HELPER_VERSION)
"""


class UpdateError(Exception):
    """The message is fixed text for the owner; it never carries exception detail."""


def is_installed_copy(root):
    """True when `root` is the folder the installer made, not a project checkout."""
    try:
        text = (Path(root) / "pyproject.toml").read_text(encoding="utf-8")
    except OSError:
        return False
    return INSTALLED_MARK in text


def _origin(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower())


class _SameOrigin(urllib.request.HTTPRedirectHandler):
    def __init__(self, site):
        self.origin = _origin(site)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if _origin(newurl) != self.origin:
            raise UpdateError("The site sent the download somewhere else. Refused.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(site, opener=None):
    """The bundle's bytes, from `site` only."""
    opener = opener or urllib.request.build_opener(_SameOrigin(site))
    try:
        with opener.open(site + BUNDLE_PATH, timeout=FETCH_SECONDS) as response:
            if response.status != 200:
                raise UpdateError("The site did not give the new helper.")
            data = response.read(MAX_ZIP + 1)
    except UpdateError:
        raise
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise UpdateError("Could not download the new helper from the site.") from exc
    if len(data) > MAX_ZIP:
        raise UpdateError("The new helper download was too large. Refused.")
    return data


def read_bundle(data):
    """{name: bytes} for a bundle that passes every check, else UpdateError."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError) as exc:
        raise UpdateError("The download is not a valid helper bundle.") from exc
    if len(infos) > MAX_FILES:
        raise UpdateError("The helper bundle has too many files. Refused.")
    files, total = {}, 0
    for info in infos:
        name = info.filename
        mode = info.external_attr >> 16
        if (
            not _NAME.fullmatch(name)
            or name in files
            or info.is_dir()
            or stat.S_IFMT(mode) not in (0, stat.S_IFREG)
        ):
            raise UpdateError("The helper bundle holds an unexpected file. Refused.")
        total += info.file_size
        if total > MAX_UNPACKED:
            raise UpdateError("The helper bundle is too large unpacked. Refused.")
        try:
            files[name] = archive.read(info)
        except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
            raise UpdateError("The download is not a valid helper bundle.") from exc
    if any(name not in files for name in REQUIRED):
        raise UpdateError("The helper bundle is missing a file. Refused.")
    return files


def bundle_version(files):
    match = _VERSION.search(files["laptop/helper.py"].decode("utf-8", "replace"))
    if not match:
        raise UpdateError("The helper bundle has no version number. Refused.")
    return int(match.group(1))


def stage(root, files):
    folder = Path(root) / STAGING
    shutil.rmtree(folder, ignore_errors=True)
    for name, data in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return folder


def selftest(folder, expected, run=subprocess.run, python=sys.executable):
    """Start the staged code once, away from the live files. Raises UpdateError."""
    try:
        done = run(
            [python, "-I", "-c", SELFTEST_CODE, str(folder)],
            capture_output=True,
            text=True,
            timeout=SELFTEST_SECONDS,
            cwd=str(folder),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpdateError("The new helper did not start. Nothing was changed.") from exc
    if done.returncode != 0 or done.stdout.strip() != str(expected):
        raise UpdateError(
            "The new helper did not pass its start-up check. Nothing was changed."
        )


def swap(root, files):
    """Write the files in, one by one, keeping the old ones; undo if one fails."""
    root = Path(root)
    backup = root / BACKUP
    shutil.rmtree(backup, ignore_errors=True)
    written = []
    try:
        for name, data in files.items():
            target = root / name
            if target.exists():
                (backup / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup / name)
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".new")
            temp.write_bytes(data)
            os.replace(temp, target)
            written.append(name)
    except OSError as exc:
        for name in written:
            saved = backup / name
            try:
                if saved.exists():
                    os.replace(saved, root / name)
                else:
                    (root / name).unlink(missing_ok=True)
            except OSError:
                pass
        for name in files:
            (root / (name + ".new")).unlink(missing_ok=True)
        raise UpdateError(
            "Could not replace the helper's files. Nothing was changed."
        ) from exc


def apply(root, site, current, *, fetch_fn=fetch, selftest_fn=selftest):
    """Update the installed copy in `root` if the site has a newer helper.

    Returns {"updated": False, "version": n} when there is nothing newer, else
    {"updated": True, "from": old, "to": new}. The caller restarts the helper.
    """
    if not is_installed_copy(root):
        raise UpdateError(
            "This helper runs from a project folder, not the installed copy. "
            "Update it with git instead."
        )
    files = read_bundle(fetch_fn(site))
    newest = bundle_version(files)
    if newest <= current:
        return {"updated": False, "version": current}
    folder = stage(root, files)
    try:
        selftest_fn(folder, newest)
        swap(root, files)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {"updated": True, "from": current, "to": newest}
