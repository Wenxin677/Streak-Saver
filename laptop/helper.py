"""A small local helper so the Settings page can start the laptop bot.

The website cannot move your mouse. This helper runs on your laptop, listens
only on 127.0.0.1, and starts streak_bot when the Settings page asks it to.

    uv run --group laptop python laptop/helper.py --site https://YOUR-SITE
    uv run --group laptop python laptop/helper.py capture

One-time setup: double-click laptop/install.command (Mac) or laptop/install.bat
(Windows). It runs `install` below: remembers the site address, makes the
token, starts the helper at every login, cuts the pictures if they are missing
and opens the Settings page, which pairs itself with the helper. The Connect
button there does the rest.

    uv run --group laptop python laptop/helper.py install
    uv run --group laptop python laptop/helper.py uninstall
    uv run --group laptop python laptop/helper.py pair

laptop/start-helper.command and .bat still start it by hand in a window.

The first start makes a random token and saves it in your config folder (mode
600). The Settings page gets it once, from /pair, during a short window that
`install` or `pair` opens. Every other request must carry that token and come
from the page at --site, and the Host header must be the loopback address, so a
stranger's web page (or a DNS-rebinding trick) cannot make the mouse click.

`capture` is a wizard that cuts the three pictures the bot needs from your
screen (see docs/architecture/components/laptop-bot.md).
"""

import argparse
import hmac
import importlib.util
import json
import math
import os
import plistlib
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

try:
    from laptop import scan, sender, streak_bot, updater, warm
except ImportError:  # run as `python laptop/helper.py`
    import scan
    import sender
    import streak_bot
    import updater
    import warm

# Bumped whenever the helper changes in a way the site needs. The Settings page
# compares it with the copy the site hands out, to say "update the helper".
HELPER_VERSION = 40
# CREATE_NO_WINDOW. Never add DETACHED_PROCESS (0x8) to it: that cancels this flag
# and the new helper's child python opens a visible console.
WINDOWS_NO_WINDOW = 0x08000000
HOST = "127.0.0.1"
DEFAULT_PORT = 18765
# The body is {"dry_run": true, "handles": [...]}; anything bigger is refused unread.
MAX_BODY = 32 * 1024
# /scan may also carry the stored top chats of a quick read.
MAX_SCAN_BODY = 128 * 1024
# /warm carries at most {"profile": key, "power": {charging, level}, "mode": word,
# "accounts": [up to 5 keys], "all_on_battery": bool}; /warm/close only
# {"profile": key}.
WARM_MAX_BODY = 1024
# Sends that may go at once, each for its own account (a `together` run), and how
# many finished sends /status keeps for the page to collect.
MAX_TOGETHER = 2
MAX_DONE = 5
# Which TikTok account's browser folder to use. The site sends a short key per
# account; no key means the original folder (the first account).
PROFILE_KEY = re.compile(r"[a-z0-9]{1,16}")


def profile_dir(key=""):
    """The browser folder that holds one TikTok account's login."""
    if not key:
        return config_dir() / "tiktok-profile"
    return config_dir() / f"tiktok-profile-{key}"


def clean_profile(value):
    """The key if it is a short lowercase word, "" for none, None if invalid."""
    if value is None or value == "":
        return ""
    if isinstance(value, str) and PROFILE_KEY.fullmatch(value):
        return value
    return None


def parse_power(value):
    """The (charging, level) of a beat, None when unreadable (missing or null),
    False when the shape is wrong. charging is True, False or None; level is a
    finite number from 0 to 1 or None; a bool is not a number."""
    if value is None:
        return None
    if not isinstance(value, dict):
        return False
    charging = value.get("charging")
    level = value.get("level")
    if charging is not None and not isinstance(charging, bool):
        return False
    if level is not None:
        if isinstance(level, bool) or not isinstance(level, (int, float)):
            return False
        try:
            if not math.isfinite(level) or not 0 <= level <= 1:
                return False
        except OverflowError:
            return False
    return (charging, level)


SOCKET_TIMEOUT = 10
TOKEN_MIN_LENGTH = 32

# Sizes of a cut picture, in screenshot pixels, per side.
MIN_SIDE = 8
MAX_SIDE = 400
COUNTDOWN = 5
# After `install` or `pair`, the Settings page may fetch the token once, this long.
PAIR_WINDOW = 600
# Without a window, the laptop asks the owner. How long the prompt waits, and how
# long a refused or ignored prompt blocks the next one.
APPROVE_WAIT = 60
APPROVE_COOLDOWN = 20
SETTINGS_PATH = "/inbox/tiktok/"
LABEL = "com.streaksaver.helper"
# Quit waits this long for a stopped run to close its tab before shutting down.
QUIT_WAIT = 20


# ----- the token ---------------------------------------------------------


def config_dir(environ=None, platform=None):
    environ = os.environ if environ is None else environ
    platform = platform or sys.platform
    if platform == "win32" and environ.get("APPDATA"):
        base = Path(environ["APPDATA"])
    elif environ.get("XDG_CONFIG_HOME"):
        base = Path(environ["XDG_CONFIG_HOME"])
    else:
        base = Path.home() / ".config"
    return base / "streak-saver"


def load_or_create_token(path):
    """Return (token, created). A new token is written with mode 600."""
    try:
        existing = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        existing = ""
    if len(existing) >= TOKEN_MIN_LENGTH:
        return existing, False
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    token = secrets.token_urlsafe(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
    os.chmod(path, 0o600)
    return token, True


def normalise_origin(value):
    """`https://Example.com/` -> `https://example.com`, as a browser sends it.

    Raises ValueError for anything that is not a plain origin. Plain http is
    only accepted for the loopback address (local development).
    """
    parts = urlsplit((value or "").strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("--site must look like https://your-site.example.com")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("--site must be only the origin, with no path")
    if parts.username or parts.password:
        raise ValueError("--site must not contain a user name or password")
    host = parts.hostname.lower()
    if parts.scheme == "http" and host not in ("127.0.0.1", "localhost"):
        raise ValueError("--site must be https (http only for localhost)")
    default = 443 if parts.scheme == "https" else 80
    port = parts.port
    shown = f"[{host}]" if ":" in host else host
    suffix = f":{port}" if port and port != default else ""
    return f"{parts.scheme}://{shown}{suffix}"


def resolve_site(given, path, ask=None):
    """The Settings page's origin: --site, else the one saved last time, else ask.

    A valid origin is saved so a double-click launcher needs no arguments.
    Raises ValueError when there is none or it is not a plain origin.
    """
    value = given
    if not value:
        try:
            value = path.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            value = ""
    if not value and ask:
        value = ask("Address of your Streak Saver site (https://...): ")
    site = normalise_origin(value)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(site + "\n", encoding="utf-8")
    return site


def ask_owner(site, platform=None, run=None):
    """Show an Allow / Don't allow prompt on this laptop. True only on Allow.

    Windows uses a message box, Mac a dialog from osascript; any other system,
    a missing tool or a timeout means no. The default button is Don't allow.
    """
    platform = platform or sys.platform
    run = run or subprocess.run
    shown = "".join(c for c in site if c.isalnum() or c in ".-:/[]")
    text = (
        f"The Streak Saver page at {shown} wants to connect to this computer, "
        "so it can send your streak stickers by moving the mouse. "
        "Only allow this if you just pressed Connect."
    )
    try:
        if platform == "win32":
            import ctypes

            # Yes/No, question icon, No is the default, always on top.
            flags = 0x4 | 0x20 | 0x100 | 0x40000 | 0x10000
            answer = ctypes.windll.user32.MessageBoxW(0, text, "Nyro", flags)
            return answer == 6
        if platform == "darwin":
            script = (
                f'display dialog "{text}" with title "Nyro" '
                'buttons {"Don\'t allow", "Allow"} default button "Don\'t allow" '
                f"with icon note giving up after {APPROVE_WAIT}"
            )
            done = run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=APPROVE_WAIT + 10,
            )
            return done.returncode == 0 and "button returned:Allow" in done.stdout
    except OSError, AttributeError, subprocess.SubprocessError:
        return False
    return False


def arm_pairing(path, now=None):
    """Open the pairing window: the page may fetch the token once, soon."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(str(int(time.time() if now is None else now)) + "\n")


def claim_pairing(path, now=None, window=PAIR_WINDOW):
    """True once per `arm_pairing`, and only while the window is open."""
    try:
        stamp = int(path.read_text(encoding="utf-8").strip())
        path.unlink()  # whoever removes the file wins; a second caller fails
    except FileNotFoundError, ValueError, OSError:
        return False
    return 0 <= (time.time() if now is None else now) - stamp <= window


# ----- the request logic (no sockets) ------------------------------------


@dataclass
class Response:
    status: int
    body: dict | None = None
    headers: dict = field(default_factory=dict)


def _gui_installed():
    return importlib.util.find_spec("pyautogui") is not None


def _scan_installed():
    return importlib.util.find_spec("playwright") is not None


TIME_KEYS = ("launch_ms", "load_ms", "names_ms", "scroll_ms", "end_ms", "total_ms")
MAX_TIME_MS = 3_600_000  # an hour: anything above is not a real time


def clean_times(value):
    """The read's phase times: only the known keys, each a whole number of
    milliseconds from 0 to an hour. Anything else is dropped."""
    if not isinstance(value, dict):
        return {}
    return {
        k: v
        for k in TIME_KEYS
        if isinstance(v := value.get(k), int)
        and not isinstance(v, bool)
        and 0 <= v <= MAX_TIME_MS
    }


SEND_TIME_KEYS = ("open_ms", "pause_ms", "scroll_ms", "chat_ms", "total_ms")
MAX_PASSES = 1000


def clean_send_times(value):
    """The send's phase times: only the known keys, each a whole number of
    milliseconds from 0 to an hour, and `passes` as a whole number. Anything
    else is dropped."""
    if not isinstance(value, dict):
        return {}
    times = {
        k: v
        for k in SEND_TIME_KEYS
        if isinstance(v := value.get(k), int)
        and not isinstance(v, bool)
        and 0 <= v <= MAX_TIME_MS
    }
    passes = value.get("passes")
    if isinstance(passes, int) and not isinstance(passes, bool):
        if 0 <= passes <= MAX_PASSES:
            times["passes"] = passes
    return times


def safe_problem(exc):
    """Words for the page. Never the exception text, only what to do."""
    name = type(exc).__name__
    if name == "FailSafeException":
        return "Stopped: the mouse was moved into a screen corner."
    if isinstance(exc, ImportError):
        return "The laptop packages are missing. Run: uv sync --group laptop"
    return "The run stopped on an error. Look at Nyro's terminal window."


@dataclass
class Run:
    """One send that is going: its id, account, its own stop flag and progress."""

    id: int
    profile: str
    kind: str  # "send"
    together: bool
    stop: threading.Event = field(default_factory=threading.Event)
    progress: tuple | None = None  # (total, the live result) for a send by handles
    thread: threading.Thread | None = None


class HelperCore:
    """Auth, routing and run state. `run_bot(dry_run)` returns a streak_bot.Result."""

    def __init__(
        self,
        *,
        token,
        site,
        images,
        run_bot,
        port=DEFAULT_PORT,
        gui_installed=None,
        scan_chats=None,
        send_chats=None,
        scan_installed=None,
        on_quit=None,
        pair_claim=None,
        pair_approve=None,
        apply_update=None,
        on_restart=None,
        warm_pool=None,
    ):
        if len(token) < TOKEN_MIN_LENGTH:
            raise ValueError("token too short")
        self._token_text = token
        self._token = token.encode("utf-8")
        self.pair_claim = pair_claim
        self.pair_approve = pair_approve
        self._approving = threading.Lock()
        self._approve_blocked_until = 0.0
        self.site = normalise_origin(site)
        self.images = Path(images)
        self.run_bot = run_bot
        self.port = port
        self.gui_installed = gui_installed or _gui_installed
        self.scan_chats = scan_chats
        self.send_chats = send_chats
        self.scan_installed = scan_installed or _scan_installed
        self._scan = {
            "running": False,
            "phase": "",
            "chats": None,
            "problem": "",
            "problem_kind": "",
        }
        self._busy = None  # {"kind": "read", "profile": key} while a read runs
        self._lock = threading.Lock()
        self._runs = {}  # profile -> Run, the sends that are going, in start order
        self._done = {}  # profile -> finished entry, oldest first, at most MAX_DONE
        self._run_seq = 0  # the id the next run gets
        self._last = None  # the last finished send of any profile
        self._thread = None
        self._scan_thread = None
        self._stop = threading.Event()  # the read's; each send has its own
        self.on_quit = on_quit
        # apply_update(site, version) -> dict, or None when this is not an installed
        # copy; on_restart() is called once new files are in place (ADR-0012).
        self.apply_update = apply_update
        self.on_restart = on_restart
        self._updating = False
        # warm.WarmPool, or None: the hidden window kept open for one account.
        self.warm_pool = warm_pool
        self._warm_open = 0  # windows open at the last beat, for the log line

    def busy(self):
        """True while a read, a send or an update runs (the pool opens no window)."""
        with self._lock:
            return self._send_running() or self._scan["running"] or self._updating

    def _send_running(self):
        """True while any send goes. Call with the lock held."""
        return bool(self._runs)

    # -- checks

    def _host_ok(self, headers):
        allowed = {f"{HOST}:{self.port}", f"localhost:{self.port}"}
        return headers.get("host", "").lower() in allowed

    def _origin_ok(self, headers):
        return headers.get("origin", "") == self.site

    def _token_ok(self, headers):
        scheme, _, given = headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer":
            return False
        return hmac.compare_digest(given.strip().encode("utf-8"), self._token)

    def _cors(self):
        return {
            "Access-Control-Allow-Origin": self.site,
            "Access-Control-Allow-Private-Network": "true",
            "Vary": "Origin",
        }

    @staticmethod
    def _denied(headers=None):
        # No detail on purpose: it must not help a guesser.
        return Response(403, None, headers or {})

    # -- entry point

    def handle(self, method, path, headers, read_body=lambda n: b""):
        """`headers` has lower-case names; `read_body(n)` returns n body bytes."""
        if not self._host_ok(headers) or not self._origin_ok(headers):
            return self._denied()
        cors = self._cors()
        if method == "OPTIONS":
            return Response(
                204,
                None,
                {
                    **cors,
                    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                    "Access-Control-Allow-Headers": "Authorization, Content-Type",
                    "Access-Control-Max-Age": "600",
                },
            )
        if (method, path) == ("GET", "/pair"):
            # No token yet: the window `install`/`pair` opened is the proof.
            if self.pair_claim and self.pair_claim():
                return Response(200, {"token": self._token_text}, cors)
            # No window: ask the owner on this laptop. The page's request waits.
            if self._owner_approves():
                return Response(200, {"token": self._token_text}, cors)
            return self._denied(cors)
        if not self._token_ok(headers):
            return self._denied(cors)
        route = {
            ("GET", "/status"): lambda: self._status(),
            ("GET", "/result"): lambda: self._result(),
            ("POST", "/run"): lambda: self._run(headers, read_body),
            ("GET", "/scan"): lambda: self._scan_state(),
            ("POST", "/scan"): lambda: self._start_scan(headers, read_body),
            ("POST", "/stop"): lambda: self._stop_run(headers, read_body),
            ("POST", "/quit"): lambda: self._quit(),
            ("POST", "/update"): lambda: self._update(),
            ("POST", "/warm"): lambda: self._warm(headers, read_body),
            ("POST", "/warm/close"): lambda: self._warm(headers, read_body, True),
        }.get((method, path))
        if route is None:
            known = path in (
                "/status",
                "/result",
                "/run",
                "/scan",
                "/stop",
                "/quit",
                "/update",
                "/warm",
                "/warm/close",
                "/pair",
            )
            response = Response(405 if known else 404, {"error": "Not available."})
        else:
            response = route()
        response.headers = {**cors, **response.headers}
        return response

    def _owner_approves(self):
        """Ask the person at the laptop; one prompt at a time, a pause after a no."""
        if not self.pair_approve or time.monotonic() < self._approve_blocked_until:
            return False
        if not self._approving.acquire(blocking=False):
            return False  # a prompt is already on screen
        try:
            if self.pair_approve():
                return True
            self._approve_blocked_until = time.monotonic() + APPROVE_COOLDOWN
            return False
        finally:
            self._approving.release()

    # -- endpoints

    def _status(self):
        present = {name: (self.images / name).is_file() for name in streak_bot.NEEDED}
        gui = bool(self.gui_installed())
        with self._lock:
            running, last = self._send_running(), self._last
            first = next(iter(self._runs.values()), None)
            progress = first.progress if first else None
            if self._busy:
                busy = dict(self._busy)
            elif first:
                busy = {"kind": "send", "profile": first.profile}
            else:
                busy = None
            runs = [self._run_entry(r) for r in self._runs.values()]
            runs += [dict(e) for e in self._done.values()]
        return Response(
            200,
            {
                "version": HELPER_VERSION,
                "ready": gui and all(present.values()),
                "gui_installed": gui,
                "running": running,
                "busy": busy,
                "scanning": self._scan["running"],
                "can_scan": bool(self.scan_chats) and bool(self.scan_installed()),
                "can_send": bool(self.send_chats) and bool(self.scan_installed()),
                "can_update": bool(self.apply_update) and bool(self.on_restart),
                "can_warm": self._can_warm(),
                "can_send_together": True,
                "max_together": MAX_TOGETHER,
                "runs": runs,
                "warm": self.warm_pool.state() if self.warm_pool else [],
                "images": present,
                "last": last,
                "progress": self._progress_of(progress) if running else None,
            },
        )

    def _run_entry(self, run):
        """A running send as /status lists it. Call with the lock held."""
        return {
            "id": run.id,
            "profile": run.profile,
            "kind": run.kind,
            "together": run.together,
            "state": "running",
            "progress": self._progress_of(run.progress),
            "last": None,
        }

    @staticmethod
    def _progress_of(progress):
        """{done, total} for a send by chat names that is running, else None."""
        if not progress:
            return None
        total, out = progress
        done = len(out["sent"]) + len(out["emoji"]) + len(out["failed"])
        return {"done": min(done, total), "total": total}

    def _result(self):
        with self._lock:
            running, last = self._send_running(), self._last
        if running:
            return Response(409, {"error": "A run is in progress."})
        if last is None:
            return Response(404, {"error": "No finished run yet."})
        return Response(200, last)

    def _run(self, headers, read_body):
        length = headers.get("content-length", "")
        if not length.isascii() or not length.isdigit():
            return Response(400, {"error": "Send a JSON body."})
        if int(length) > MAX_BODY:
            return Response(413, {"error": "The request is too large."})
        try:
            data = json.loads(read_body(int(length)) or b"null")
        except ValueError, RecursionError:
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("dry_run"), bool):
            return Response(400, {"error": "dry_run must be true or false."})
        handles = None
        emoji_only = data.get("emoji", False)
        if not isinstance(emoji_only, bool) or (emoji_only and "handles" not in data):
            return Response(400, {"error": "emoji must be true or false."})
        profile = clean_profile(data.get("profile"))
        if profile is None:
            return Response(400, {"error": "profile must be a short lowercase word."})
        together = data.get("together", False)
        if not isinstance(together, bool):
            return Response(400, {"error": "together must be true or false."})
        if together and "handles" not in data:
            return Response(400, {"error": "together needs a list of chats."})
        if "handles" in data:  # the browser-window way: no pictures needed
            handles = sender.clean_handles(data["handles"])
            if handles is None or not self.send_chats:
                return Response(400, {"error": "handles must be a list of chat names."})
            if not handles:
                return Response(422, {"error": "No streak chats to send to."})
            if not self.scan_installed():
                return Response(422, {"error": "The laptop packages are missing."})
        else:
            missing = streak_bot.missing_images(self.images)
            if missing:
                return Response(
                    422, {"error": "Pictures are missing.", "missing": missing}
                )
            if not self.gui_installed():
                return Response(422, {"error": "The laptop packages are missing."})
        with self._lock:
            if self._scan["running"] or self._updating:
                return Response(409, {"error": "A run is already in progress."})
            if together:
                # only with other together runs, of other accounts, up to the cap
                if (
                    any(not r.together for r in self._runs.values())
                    or profile in self._runs
                    or len(self._runs) >= MAX_TOGETHER
                ):
                    return Response(409, {"error": "A run is already in progress."})
            elif self._send_running():
                return Response(409, {"error": "A run is already in progress."})
            self._run_seq += 1
            run = Run(self._run_seq, profile, "send", together)
            self._runs[profile] = run
            self._done.pop(profile, None)  # the new run replaces its finished entry
            run.thread = self._thread = threading.Thread(
                target=self._work,
                args=(run, data["dry_run"], handles, emoji_only),
                daemon=True,
            )
            run.thread.start()
        return Response(
            202, {"started": True, "dry_run": data["dry_run"], "run": run.id}
        )

    def _stop_run(self, headers=None, read_body=None):
        """Ask the running bot to end at its next step. Nothing running is fine.
        An optional small JSON body {"profile": key} stops only that account's
        send; no body stops every send and the read."""
        profile = None
        length = (headers or {}).get("content-length", "")
        if length not in ("", "0"):
            if not length.isascii() or not length.isdigit():
                return Response(400, {"error": "Send a small JSON body."})
            if int(length) > WARM_MAX_BODY:
                return Response(413, {"error": "The request is too large."})
            try:
                data = json.loads(read_body(int(length)) or b"null")
            except ValueError, RecursionError:
                data = None
            if not isinstance(data, dict):
                return Response(400, {"error": "Send a JSON body."})
            if "profile" in data:
                profile = clean_profile(data["profile"])
                if profile is None:
                    return Response(
                        400, {"error": "profile must be a short lowercase word."}
                    )
        with self._lock:
            if profile is None:
                running = self._send_running() or self._scan["running"]
                for run in self._runs.values():
                    run.stop.set()
                if self._scan["running"]:
                    self._stop.set()
            else:
                run = self._runs.get(profile)
                running = run is not None
                if run:
                    run.stop.set()
        return Response(202 if running else 200, {"stopping": running})

    def _can_warm(self):
        return self.warm_pool is not None and bool(self.scan_installed())

    def _warm(self, headers, read_body, closing=False):
        """POST /warm: the owner is on the site (a heartbeat). POST /warm/close:
        close the named account's hidden window, or all. Body: {"profile": key},
        optional; other keys are ignored. A beat may add "power" ({"charging":
        bool|null, "level": 0..1|null}, or null), "mode" (auto, full, min),
        "accounts" (the linked accounts' keys) and "all_on_battery" (bool)."""
        if not self._can_warm():
            return Response(404, {"error": "Not available."})
        with self._lock:
            if self._updating:
                return Response(409, {"error": "Nyro is updating."})
        data = {}
        length = headers.get("content-length", "")
        if length not in ("", "0"):
            if not length.isascii() or not length.isdigit():
                return Response(400, {"error": "Send a small JSON body."})
            if int(length) > WARM_MAX_BODY:
                return Response(413, {"error": "The request is too large."})
            try:
                data = json.loads(read_body(int(length)) or b"null")
            except ValueError, RecursionError:
                data = None
            if not isinstance(data, dict):
                return Response(400, {"error": "Send a JSON body."})
        profile = clean_profile(data.get("profile"))
        if profile is None:
            return Response(400, {"error": "profile must be a short lowercase word."})
        if closing:
            # no "profile" key at all closes every window
            closed = self.warm_pool.close(profile if "profile" in data else None)
            return Response(202, {"closing": closed})
        power = parse_power(data.get("power"))
        mode = data.get("mode", "auto")
        if power is False:
            return Response(400, {"error": "power must be charging and level."})
        if not isinstance(mode, str) or mode not in warm.MODES:
            return Response(400, {"error": "mode must be auto, full or min."})
        accounts = self._warm_accounts(data, profile)
        all_on_battery = data.get("all_on_battery", False)
        if accounts is False:
            return Response(
                400, {"error": "accounts must be a short list of profile keys."}
            )
        if not isinstance(all_on_battery, bool):
            return Response(400, {"error": "all_on_battery must be true or false."})
        entries, policy = self.warm_pool.beat_with_policy(
            profile,
            power=power,
            mode=mode,
            accounts=accounts,
            all_on_battery=all_on_battery,
        )
        self._log_warm_count(entries)
        return Response(
            200,
            {
                "warm": entries,
                "policy": {
                    "keep_warm": policy.keep_warm,
                    "full_power": policy.full_power,
                    "idle_s": policy.idle_s,
                    "top_refresh": policy.top_refresh,
                },
            },
        )

    @staticmethod
    def _warm_accounts(data, profile):
        """The beat's account keys, repeats dropped and `profile` first; None
        when the key is missing (an older site: only `profile`); False when the
        value is not a short list of valid keys."""
        if "accounts" not in data:
            return None
        value = data["accounts"]
        if not isinstance(value, list) or len(value) > warm.MAX_WARM_ACCOUNTS:
            return False
        keys = [
            clean_profile(item) if isinstance(item, str) else None for item in value
        ]
        if any(key is None for key in keys):
            return False
        return list(dict.fromkeys([profile, *keys]))

    def _log_warm_count(self, entries):
        """Say how many windows are open, only when that changes; no keys."""
        count = sum(1 for e in entries if e["state"] in ("ready", "busy"))
        with self._lock:
            changed = count != self._warm_open
            self._warm_open = count
        if changed:
            print(f"Nyro warm windows: {count} open", flush=True)

    def _quit(self):
        """Stop any run, then ask the server to shut down after this answer."""
        if self.on_quit is None:
            return Response(404, {"error": "Not available."})
        with self._lock:
            for run in self._runs.values():
                run.stop.set()
            if self._scan["running"]:
                self._stop.set()
        if self.warm_pool:
            self.warm_pool.close_all(warm.CLOSE_WAIT_S)
        self.on_quit()
        return Response(202, {"quitting": True})

    def _resume_warm(self):
        """An update that did not restart the helper: windows may open again."""
        if self.warm_pool:
            self.warm_pool.resume()

    def _update(self):
        """Fetch the site's newer helper, swap it in, then restart (ADR-0012).

        Takes nothing from the request: the source is the saved site address.
        """
        if not self.apply_update or not self.on_restart:
            return Response(404, {"error": "Not available."})
        with self._lock:
            if self._send_running() or self._scan["running"] or self._updating:
                return Response(409, {"error": "Something is already running."})
            self._updating = True
        if self.warm_pool:
            self.warm_pool.close_all(warm.CLOSE_WAIT_S)
        try:
            out = self.apply_update(self.site, HELPER_VERSION)
        except updater.UpdateError as exc:
            self._resume_warm()
            with self._lock:
                self._updating = False
            return Response(502, {"error": str(exc)})
        except Exception:
            traceback.print_exc()
            self._resume_warm()
            with self._lock:
                self._updating = False
            return Response(500, {"error": "The update failed."})
        if not out.get("updated"):
            self._resume_warm()
            with self._lock:
                self._updating = False
            return Response(200, out)
        self.on_restart()  # stays "updating" until the process is replaced
        return Response(200, out)

    def _start_scan(self, headers=None, read_body=None):
        """Open the TikTok window and read the chat list in the background.
        An optional JSON body {"profile": key} picks the account's browser folder;
        {"background": true} opens the window off the screen (the automatic read)."""
        profile, background, reopen = "", False, False
        known, quick = None, False
        length = (headers or {}).get("content-length", "")
        if length not in ("", "0"):
            if (
                not length.isascii()
                or not length.isdigit()
                or int(length) > MAX_SCAN_BODY
            ):
                return Response(400, {"error": "Send a small JSON body."})
            try:
                data = json.loads(read_body(int(length)) or b"null")
            except ValueError, RecursionError:
                data = None
            if not isinstance(data, dict):
                return Response(400, {"error": "Send a JSON body."})
            profile = clean_profile(data.get("profile"))
            if profile is None:
                return Response(
                    400, {"error": "profile must be a short lowercase word."}
                )
            background = data.get("background", False)
            if not isinstance(background, bool):
                return Response(400, {"error": "background must be true or false."})
            reopen = data.get("reopen_to_sign_in", False)
            if not isinstance(reopen, bool):
                return Response(
                    400, {"error": "reopen_to_sign_in must be true or false."}
                )
            try:
                known = scan.clean_known(data.get("known"))
            except ValueError:
                return Response(400, {"error": "known was not understood."})
            quick = data.get("quick", False)
            if not isinstance(quick, bool):
                return Response(400, {"error": "quick must be true or false."})
            if quick and known is None:
                return Response(400, {"error": "quick needs the known chats."})
        if not self.scan_chats or not self.scan_installed():
            return Response(
                422, {"error": "The laptop packages are missing.", "setup": True}
            )
        with self._lock:
            if self._send_running() or self._scan["running"] or self._updating:
                return Response(409, {"error": "Something is already running."})
            self._scan = {
                "running": True,
                "phase": "opening",
                "chats": None,
                "problem": "",
                "problem_kind": "",
                "found": 0,
            }
            self._busy = {"kind": "read", "profile": profile}
            self._stop.clear()
            self._scan_thread = threading.Thread(
                target=self._scan_work,
                args=(profile, background, reopen, known, quick),
                daemon=True,
            )
            self._scan_thread.start()
        return Response(202, {"started": True})

    def _scan_state(self):
        with self._lock:
            return Response(200, dict(self._scan))

    def _set_phase(self, phase):
        with self._lock:
            self._scan["phase"] = phase

    def _set_found(self, n):
        """How many chats the read has kept so far (a count, nothing else)."""
        with self._lock:
            self._scan["found"] = int(n)

    def _scan_work(
        self, profile="", background=False, reopen=False, known=None, quick=False
    ):
        chats, problem, kind = None, "", ""
        extra = {"found": self._set_found}  # the rest only when asked for
        if profile:
            extra["profile"] = profile
        if background:
            extra["background"] = True
            if reopen:
                extra["reopen_to_sign_in"] = True
        if known is not None:
            extra["known"] = known
            extra["quick"] = quick
        taken = {}  # "stats": this read's numbers, copied while the read gate was held
        try:
            chats = None
            if background:
                chats = self._warm_read(profile, known, quick, taken)
            elif self._can_warm():
                self._close_warm(profile)  # Connect never uses the warm window
            if chats is None:
                with warm.read_gate(self._stop.is_set):
                    chats = self.scan_chats(self._stop.is_set, self._set_phase, **extra)
                    taken["stats"] = dict(getattr(scan, "LAST_STATS", None) or {})
                if chats and self.warm_pool:
                    self.warm_pool.clear_problem(profile)
        except scan.SignInNeeded as exc:
            problem, kind = str(exc), "signin"
        except scan.ChatsNotShown as exc:
            problem, kind = str(exc), "check"
        except scan.ScanError as exc:
            problem = str(exc)
        except Exception as exc:
            traceback.print_exc()
            problem = safe_problem(exc)
        with self._lock:
            self._busy = None
            self._scan = {
                "running": False,
                "phase": "done" if chats else "error",
                "chats": chats,
                "problem": problem,
                "problem_kind": kind,
                "found": len(chats or []),
            }
            stats = taken.get("stats")
            me = (stats or {}).get("me", "") if chats else ""
            # the signed-in @name (no "@"), or "": never part of the read's numbers
            ok = isinstance(me, str) and scan.USERNAME.fullmatch(me)
            self._scan["me"] = me if ok else ""
            if chats and stats:  # how the read went, for the page to show
                self._scan["stats"] = {
                    k: stats[k]
                    for k in (
                        "rows",
                        "chats",
                        "same_name",
                        "skipped",
                        "rounds",
                        "ids",
                        "stop",
                    )
                    if k in stats
                }
                if stats.get("mode") in ("quick", "full"):
                    self._scan["stats"]["mode"] = stats["mode"]
                if isinstance(stats.get("partial"), bool):
                    self._scan["stats"]["partial"] = stats["partial"]
                if stats.get("fallback") in (
                    "",
                    "unreadable",
                    "far_off",
                    "top_missing",
                ):
                    self._scan["stats"]["fallback"] = stats["fallback"]
                stop_at = stats.get("quick_stop_at", False)
                if stop_at is None or (
                    type(stop_at) is int and 0 <= stop_at <= scan.MAX_CHATS
                ):
                    self._scan["stats"]["quick_stop_at"] = stop_at
                times = clean_times(stats.get("times"))
                if times:
                    self._scan["stats"]["times"] = times

    def _close_warm(self, profile):
        """Close the account's warm window and wait, before a cold launch uses
        its folder."""
        self.warm_pool.close(profile)
        if not self.warm_pool.wait_closed(profile):
            raise scan.ScanError(warm.CLOSING_TEXT)

    def _warm_read(self, profile, known, quick, taken):
        """The chats read in the warm window, or None when there is none. The
        read's numbers are left in taken["stats"] (a copy, not the global)."""
        if not self._can_warm():
            return None

        job = warm.read_job(
            known=known,
            quick=quick,
            found=self._set_found,
            say=self._set_phase,
            stats_out=taken,
        )

        try:
            return self.warm_pool.run_in(profile, job, self._stop.is_set)
        except warm.WarmUnavailable:
            return None

    def _warm_send(self, run, dry_run, handles, emoji_only, live):
        """The send done in the warm window, or None when there is none."""
        if not self._can_warm():
            return None

        def job(page, context, sel, should_stop, ids, window):
            return sender.send_on_page(
                page,
                context,
                sel,
                handles,
                dry_run,
                should_stop,
                emoji_only=emoji_only,
                background=True,
                out=live,
                navigate=False,
                on_new_page=window.use_page,
            )

        try:
            return self.warm_pool.run_in(run.profile, job, run.stop.is_set)
        except warm.WarmUnavailable:
            return None

    def _work(self, run, dry_run, handles=None, emoji_only=False):
        try:
            if handles is not None:
                last = self._work_handles(run, dry_run, handles, emoji_only)
            else:
                last = self._work_pictures(run, dry_run)
        except scan.SignInNeeded as exc:
            last = self._failed(dry_run, str(exc), "signin")
        except scan.ChatsNotShown as exc:
            last = self._failed(dry_run, str(exc), "check")
        except scan.ScanError as exc:
            last = self._failed(dry_run, str(exc))
        except Exception as exc:
            traceback.print_exc()
            last = self._failed(dry_run, safe_problem(exc))
        with self._lock:
            self._last = last
            self._runs.pop(run.profile, None)
            self._done.pop(run.profile, None)
            self._done[run.profile] = {
                "id": run.id,
                "profile": run.profile,
                "kind": run.kind,
                "together": run.together,
                "state": "done",
                "progress": None,
                "last": last,
            }
            while len(self._done) > MAX_DONE:
                del self._done[next(iter(self._done))]

    @staticmethod
    def _failed(dry_run, problem, kind=""):
        return {
            "dry_run": dry_run,
            "ok": False,
            "sent": 0,
            "skipped": 0,
            "problem": problem,
            "problem_kind": kind,
        }

    def _work_handles(self, run, dry_run, handles, emoji_only=False):
        profile = run.profile
        extra = {}  # only passed when asked for, so older callers still work
        if emoji_only:
            extra["emoji_only"] = True
        if profile:
            extra["profile"] = profile
        live = {"sent": [], "emoji": [], "failed": [], "missing": [], "problem": ""}
        with self._lock:
            run.progress = (len(handles), live)
        extra["out"] = live  # the bot fills it as it goes; /status reads it
        started = time.monotonic()
        out = self._warm_send(run, dry_run, handles, emoji_only, live)
        if out is None:
            out = self.send_chats(dry_run, run.stop.is_set, handles, **extra)
            if self.warm_pool and not out["problem"]:
                self.warm_pool.clear_problem(profile)
        # Counts only: stdout goes to helper.log, which must not hold names.
        done = len(out["sent"]) + len(out["emoji"])
        seconds = time.monotonic() - started
        times = clean_send_times(out.get("times"))
        if times:  # numbers only, like the line below
            shown = ", ".join(f"{k.removesuffix('_ms')} {v}" for k, v in times.items())
            print(f"Nyro send times (ms): {shown}", flush=True)
        print(
            f"Nyro sent {done} of {len(handles)} chats in {seconds:.0f} s", flush=True
        )
        result = {
            "dry_run": dry_run,
            "ok": not out["failed"] and not out["problem"],
            "sent": len(out["sent"]) + len(out["emoji"]),
            "skipped": len(out["failed"]),
            "problem": out["problem"],
            "problem_kind": out.get("problem_kind", ""),
            "sent_handles": out["sent"],
            "emoji_handles": out["emoji"],
            "failed_handles": out["failed"],
            "missing_handles": out.get("missing", []),
        }
        if times:
            result["stats"] = {"times": times}
        return result

    def _work_pictures(self, run, dry_run):
        result = self.run_bot(dry_run, run.stop.is_set)
        return {
            "dry_run": dry_run,
            "ok": result.ok,
            "sent": len(result.sent),
            "skipped": len(result.failed),
            "problem": result.problem,
            "problem_kind": "",
        }

    def wait(self, timeout=None):
        """For tests: wait for the background run to end."""
        with self._lock:
            threads = [r.thread for r in self._runs.values()]
        for thread in (*threads, self._thread, self._scan_thread):
            if thread:
                thread.join(timeout)


# ----- the sockets -------------------------------------------------------


def make_handler(core):
    class Handler(BaseHTTPRequestHandler):
        timeout = SOCKET_TIMEOUT
        protocol_version = "HTTP/1.0"

        def _dispatch(self):
            headers = {k.lower(): v for k, v in self.headers.items()}
            response = core.handle(
                self.command, self.path, headers, lambda n: self.rfile.read(n)
            )
            payload = (
                b"" if response.body is None else json.dumps(response.body).encode()
            )
            self.send_response(response.status)
            if payload:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

        do_GET = do_POST = do_OPTIONS = do_HEAD = _dispatch
        do_PUT = do_DELETE = do_PATCH = _dispatch

        def log_message(self, format, *args):
            pass  # nothing about requests is printed or kept

    return Handler


def make_server(core, port):
    """Bind to the loopback address only. Port 0 picks a free one (tests)."""
    server = ThreadingHTTPServer((HOST, port), make_handler(core))
    server.daemon_threads = True
    core.port = server.server_address[1]
    return server


def real_sender():
    # Sending needs no one at the window, so it always runs off the screen; the
    # window closes when the last chat is done.
    def run(dry_run, should_stop, handles, emoji_only=False, profile="", out=None):
        return sender.send_chats(
            profile_dir(profile),
            handles,
            dry_run,
            should_stop,
            emoji_only=emoji_only,
            background=True,
            out=out,
        )

    return run


def real_scanner():
    def run(
        should_stop,
        say,
        profile="",
        background=False,
        reopen_to_sign_in=False,
        found=None,
        known=None,
        quick=False,
    ):
        return scan.scan(
            profile_dir(profile),
            should_stop,
            say,
            background=background,
            reopen_to_sign_in=reopen_to_sign_in,
            found=found,
            known=known,
            quick=quick,
        )

    return run


def real_runner(images, confidence):
    def run(dry_run, should_stop):
        time.sleep(streak_bot.START_DELAY)
        screen = streak_bot.RealScreen(confidence)
        bot = streak_bot.Bot(screen, images, dry_run=dry_run, should_stop=should_stop)
        return bot.run()

    return run


# ----- guided capture ----------------------------------------------------

CAPTURES = (
    (
        "streak.png",
        "the streak FLAME next to a chat name",
        "Open TikTok Messages with a streak chat visible.",
    ),
    (
        "sticker_button.png",
        "the STICKER BUTTON beside the message box",
        "Open a streak chat so its message box is visible.",
    ),
    (
        "sticker.png",
        "the STICKER you want sent",
        "Open a streak chat and click the sticker button so the sticker panel is open.",
    ),
)


def order_corners(first, second):
    """Two mouse positions in any order -> (left, top, right, bottom)."""
    (x1, y1), (x2, y2) = first, second
    return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))


def screenshot_box(corners, scale):
    """Mouse-space corners -> pixels of the screenshot, which can be larger."""
    return tuple(round(value * scale) for value in corners)


def check_size(box):
    """None when the cut is a sensible size, else a sentence saying what is wrong."""
    width, height = box[2] - box[0], box[3] - box[1]
    if width <= 0 or height <= 0:
        return "The two corners are the same spot. Try again."
    if width < MIN_SIDE or height < MIN_SIDE:
        return f"{width}x{height} px is too small. Include a little more around it."
    if width > MAX_SIDE or height > MAX_SIDE:
        return f"{width}x{height} px is too big. Cut only the item itself."
    return None


def capture_one(screen, name, what, intro, *, ask, say, sleep, folder):
    """Cut one picture. Returns True when saved, False when the owner skips it."""
    target = folder / name
    while True:
        say(f"\n=== {name}: {what} ===\n{intro}")
        if target.is_file():
            say(f"({name} exists; the new one replaces it only if you keep it.)")
        points = []
        for corner in ("TOP-LEFT", "BOTTOM-RIGHT"):
            ask(
                f"Hover the mouse over the {corner} corner of {what}, "
                "then press Enter here: "
            )
            points.append(tuple(screen.gui.position()))
        box = screenshot_box(order_corners(*points), screen.scale)
        problem = check_size(box)
        if problem:
            say(problem)
            continue
        say(f"Click on the browser so it is in front. Cutting in {COUNTDOWN} s...")
        sleep(COUNTDOWN)
        image = screen.gui.screenshot().crop(box)
        say(f"Cut a {image.size[0]}x{image.size[1]} px picture.")
        answer = ask("Press Enter to keep it, r to redo, s to skip: ").strip().lower()
        if answer == "r":
            continue
        if answer == "s":
            return False
        folder.mkdir(parents=True, exist_ok=True)
        part = folder / (name + ".part.png")
        image.save(part)
        os.replace(part, target)
        say(f"Saved {target}. It may show names: never commit it.")
        return True


def capture(folder, screen, *, ask=input, say=print, sleep=time.sleep):
    say(
        "Use the browser zoom (100%) and screen scaling you will run with.\n"
        "Push the mouse into a screen corner to stop."
    )
    saved = [
        capture_one(screen, n, w, i, ask=ask, say=say, sleep=sleep, folder=folder)
        for n, w, i in CAPTURES
    ]
    left = streak_bot.missing_images(folder)
    say(
        "All three pictures are in place."
        if not left
        else f"Still missing: {', '.join(left)}"
    )
    return 0 if all(saved) and not left else 1


# ----- start at login (install / uninstall / pair) ------------------------


def project_root():
    return Path(__file__).resolve().parent.parent


def service_args(uv, port):
    args = [str(uv), "run", "--group", "laptop", "python", "laptop/helper.py"]
    if port != DEFAULT_PORT:
        args += ["--port", str(port)]
    return args


def mac_plist(uv, root, port, log, path_env):
    """A LaunchAgent: start at login, restart after a crash, not after Quit."""
    return plistlib.dumps(
        {
            "Label": LABEL,
            "ProgramArguments": service_args(uv, port),
            "WorkingDirectory": str(root),
            "EnvironmentVariables": {"PATH": path_env},
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},
            "ThrottleInterval": 30,
            "StandardOutPath": str(log),
            "StandardErrorPath": str(log),
        }
    )


def windows_script(uv, root, port):
    """A Startup-folder script that runs the helper with no window."""
    for value in (uv, root):
        if '"' in str(value):
            raise ValueError("A path with a double quote cannot be used.")
    tail = " ".join(service_args("", port)[1:])
    command = f'""{uv}"" {tail}'
    return (
        'CreateObject("WScript.Shell").Run '
        f'"cmd /c cd /d ""{root}"" && {command}", 0, False\r\n'
    )


def autostart_path(platform, environ, home):
    if platform == "darwin":
        return home / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    if platform == "win32" and environ.get("APPDATA"):
        startup = Path(environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
        return startup / "Startup" / "StreakSaverHelper.vbs"
    return None


def install_autostart(*, platform, uv, root, port, config, environ, home, run):
    """Write the start-at-login file and start the helper now. Returns the path.

    `run` is subprocess.run (a fake in tests). Raises OSError/ValueError with a
    sentence for the owner when the platform is not supported.
    """
    path = autostart_path(platform, environ, home)
    if path is None:
        raise ValueError(
            "Starting at login is set up for Mac and Windows only. "
            "Use laptop/start-helper instead."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    if platform == "darwin":
        config.mkdir(parents=True, exist_ok=True, mode=0o700)
        data = mac_plist(uv, root, port, config / "helper.log", environ.get("PATH", ""))
        path.write_bytes(data)
        target = f"gui/{os.getuid()}"
        run(["launchctl", "bootout", f"{target}/{LABEL}"], capture_output=True)
        run(["launchctl", "bootstrap", target, str(path)], check=True)
    else:
        path.write_text(windows_script(uv, root, port), encoding="utf-8")
        run(["wscript", str(path)], check=True)
    return path


def remove_autostart(*, platform, environ, home, run):
    """Stop the helper and delete the start-at-login file. True if one existed."""
    path = autostart_path(platform, environ, home)
    if path is None or not path.exists():
        return False
    if platform == "darwin":
        run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    path.unlink()
    return True


def helper_is_ours(port, site):
    """True if a Streak Saver helper answers on this port.

    Sends no token: only the preflight, which this helper answers for `site`
    alone (204 with Allow-Private-Network). Anything else on the port, or
    nothing, is False.
    """
    import http.client

    try:
        connection = http.client.HTTPConnection(HOST, port, timeout=3)
        connection.request(
            "OPTIONS",
            "/status",
            headers={
                "Origin": site,
                "Access-Control-Request-Method": "GET",
            },
        )
        response = connection.getresponse()
        response.read()
        connection.close()
    except OSError, http.client.HTTPException:
        return False
    return (
        response.status == 204
        and response.getheader("Access-Control-Allow-Private-Network") == "true"
        and response.getheader("Access-Control-Allow-Origin") == site
    )


def port_in_use(port):
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, port)) == 0


def stop_running_helper(port, token, site):
    """Ask a helper that is already running to quit, so the new one can start.

    Only a helper that proves it is ours gets the token.
    """
    import http.client

    if not helper_is_ours(port, site):
        return False
    try:
        connection = http.client.HTTPConnection(HOST, port, timeout=3)
        connection.request(
            "POST",
            "/quit",
            headers={"Origin": site, "Authorization": f"Bearer {token}"},
        )
        connection.getresponse().read()
        connection.close()
    except OSError, http.client.HTTPException:
        return False
    time.sleep(1.5)
    return True


def wait_for_helper(port, site, seconds=15):
    """Poll until the helper answers; True if it did within `seconds`."""
    for _ in range(seconds):
        if helper_is_ours(port, site):
            return True
        time.sleep(1)
    return False


def port_message(port):
    return (
        f"Another program is using port {port}, so Nyro cannot start. "
        "Find it (Windows: netstat -ano | findstr :" + str(port) + "; "
        "Mac: lsof -i :" + str(port) + ") and close it, or tell the site's "
        "owner to set LAPTOP_HELPER_PORT to a free port and run this again "
        "with --port <that port>."
    )


def open_settings(site, config):
    """Open the Settings page; its Connect button fetches the token once."""
    arm_pairing(config / "helper-pair")
    return webbrowser.open(site + SETTINGS_PATH)


def install(args):
    uv = shutil.which("uv")
    if not uv:
        print("uv is not installed. See https://docs.astral.sh/uv/ and try again.")
        return 2
    config = config_dir()
    try:
        site = resolve_site(
            args.site, config / "helper-site", input if sys.stdin.isatty() else None
        )
    except ValueError as exc:
        print(exc)
        return 2
    token, _ = load_or_create_token(config / "helper-token")
    stop_running_helper(args.port, token, site)
    if port_in_use(args.port) and not helper_is_ours(args.port, site):
        print(port_message(args.port))
        return 2
    try:
        path = install_autostart(
            platform=sys.platform,
            uv=uv,
            root=project_root(),
            port=args.port,
            config=config,
            environ=os.environ,
            home=Path.home(),
            run=subprocess.run,
        )
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not set up starting at login: {exc}")
        return 2
    if not wait_for_helper(args.port, site):
        print(
            "Nyro did not start. To see why, run this in the same folder: "
            f"uv run --group laptop python laptop/helper.py --site {site}"
        )
        return 2
    print(f"Nyro will start whenever you log in ({path}). It is running now.")
    missing = streak_bot.missing_images(args.images)
    if missing and sys.stdin.isatty():
        print("\nNow the pictures the bot looks for.")
        capture(args.images, streak_bot.RealScreen(args.confidence))
    open_settings(site, config)
    print(
        f"Opened {site}{SETTINGS_PATH}. Press Connect there. You can close this window."
    )
    return 0


def uninstall(args):
    config = config_dir()
    removed = remove_autostart(
        platform=sys.platform,
        environ=os.environ,
        home=Path.home(),
        run=subprocess.run,
    )
    try:
        token = (config / "helper-token").read_text(encoding="utf-8").strip()
        site = (config / "helper-site").read_text(encoding="utf-8").strip()
        stop_running_helper(args.port, token, site)
    except OSError:
        pass
    print("Starting at login removed." if removed else "Nothing was installed.")
    return 0


def pair(args):
    config = config_dir()
    try:
        site = resolve_site(
            args.site, config / "helper-site", input if sys.stdin.isatty() else None
        )
    except ValueError as exc:
        print(exc)
        return 2
    load_or_create_token(config / "helper-token")
    open_settings(site, config)
    print(f"Opened {site}{SETTINGS_PATH}. Press Connect there.")
    return 0


# ----- command line ------------------------------------------------------


def restart_command(uv, port, python=None):
    """The command the start-at-login entry runs, so a restart is a normal start."""
    if uv:
        return service_args(uv, port)
    args = [python or sys.executable, "laptop/helper.py"]
    return args + (["--port", str(port)] if port != DEFAULT_PORT else [])


def restart_helper(
    command,
    root,
    platform=None,
    environ=None,
    execv=os.execv,
    popen=subprocess.Popen,
):
    """Start the new helper and let this one end.

    Windows: start it with no console window and return 0. Mac under launchd:
    replace this process in place (launchd keeps watching the same process) and
    only return, with 1, if that fails. Mac from a terminal and Linux: start it in
    a session of its own, so closing the terminal does not stop it, and return 0.
    Returns 1 when the new helper could not be started."""
    platform = platform or sys.platform
    environ = os.environ if environ is None else environ
    os.chdir(root)
    quiet = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "cwd": str(root),
        "close_fds": True,
    }
    try:
        if platform == "win32":
            popen(command, creationflags=WINDOWS_NO_WINDOW, **quiet)
            return 0
        if environ.get("XPC_SERVICE_NAME") == LABEL:
            execv(command[0], command)
            return 1
        popen(command, start_new_session=True, **quiet)
        return 0
    except OSError:
        print("Nyro could not restart itself. Run the setup again.")
        return 1


def _shut_down(core, server):
    """After the Quit answer is sent and a stopped run has closed its tab."""
    time.sleep(0.5)
    core.wait(QUIT_WAIT)
    server.shutdown()


def serve(args):
    try:
        site = resolve_site(
            args.site,
            config_dir() / "helper-site",
            input if sys.stdin.isatty() else None,
        )
    except ValueError as exc:
        print(exc)
        return 2
    token_path = config_dir() / "helper-token"
    token, created = load_or_create_token(token_path)
    core = HelperCore(
        token=token,
        site=site,
        images=args.images,
        run_bot=real_runner(args.images, args.confidence),
        scan_chats=real_scanner(),
        send_chats=real_sender(),
        port=args.port,
        pair_claim=lambda: claim_pairing(config_dir() / "helper-pair"),
        pair_approve=lambda: ask_owner(site),
    )
    try:
        server = make_server(core, args.port)
    except OSError as exc:
        # Most likely the helper is already running (started at login).
        print(f"Cannot listen on {HOST}:{args.port}: {exc.strerror}. Already running?")
        return 0
    core.warm_pool = warm.WarmPool(profile_dir=profile_dir, is_busy=core.busy)
    core.warm_pool.start()
    core.on_quit = lambda: threading.Thread(
        target=_shut_down, args=(core, server), daemon=True
    ).start()
    root = project_root()
    restarting = []
    if updater.is_installed_copy(root):
        core.apply_update = lambda site, current: updater.apply(root, site, current)

        def on_restart():
            restarting.append(True)
            core.on_quit()

        core.on_restart = on_restart
    print(f"Token: {'created in' if created else 'the one saved in'} {token_path}")
    missing = streak_bot.missing_images(args.images)
    if missing:
        names = ", ".join(missing)
        print(f"Missing pictures: {names}. Run: python laptop/helper.py capture")
    where = f"http://{HOST}:{server.server_address[1]}"
    print(f"Listening on {where} for {site}. The Quit button or Ctrl+C stops it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        server.server_close()
    if restarting:  # the port is free now; start the freshly installed code
        command = restart_command(shutil.which("uv"), args.port)
        return restart_helper(command, root)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "command",
        nargs="?",
        choices=("serve", "capture", "install", "uninstall", "pair"),
        default="serve",
    )
    parser.add_argument(
        "--site", help="the Settings page's origin, https://... (remembered)"
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--images", type=Path, default=streak_bot.IMAGES)
    parser.add_argument("--confidence", type=float, default=streak_bot.CONFIDENCE)
    args = parser.parse_args(argv)
    if args.command == "capture":
        return capture(args.images, streak_bot.RealScreen(args.confidence))
    handlers = {"install": install, "uninstall": uninstall, "pair": pair}
    return handlers.get(args.command, serve)(args)


if __name__ == "__main__":
    sys.exit(main())
