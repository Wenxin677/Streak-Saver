"""A hidden TikTok window kept open for one account, so a read or a send skips
the browser launch.

Playwright's sync API must be used from the thread that started it, so every
window runs in its own daemon thread. That thread starts Playwright, opens the
window, and then runs the jobs other threads hand it through a queue, one at a
time. The pool decides when a window opens and closes (the helper keeps the idle
clock); a window never closes or reloads while a job runs.

Anything wrong with a window before a job's real work starts raises
WarmUnavailable, and the caller runs the ordinary cold launch instead. Nothing
here logs a profile key, a name, an address, a cookie or a token.
"""

import queue
import threading
import time
from pathlib import Path

try:
    from laptop import scan
except ImportError:  # run as `python laptop/helper.py`
    import scan

IDLE_PLUGGED_S = 600  # no heartbeat for this long: close the window
STALE_S = 900  # a page loaded this long ago is reloaded between jobs
OPEN_WAIT_S = 60  # chat rows must show within this
TICK_S = 5
CLOSE_WAIT_S = 20
ON_SITE_S = 75  # a heartbeat this recent means the owner is on the site

MAX_PROBLEMS = 8  # profiles remembered as signed out or broken

CLOSING_TEXT = "Nyro is closing the TikTok window. Try again in a minute."


class WarmUnavailable(Exception):
    """No healthy window; the caller uses the cold path."""


def _log(text):
    print(text, flush=True)


class _Job:
    """One job handed to the owner thread, and where its outcome is left."""

    def __init__(self, func, should_stop):
        self.func = func
        self.should_stop = should_stop
        self.lock = threading.Lock()
        self.started = threading.Event()
        self.done = threading.Event()
        self.cancelled = False
        self.result = None
        self.error = None


_WAKE = object()


class WarmWindow:
    """One hidden window and the thread that owns it."""

    def __init__(self, key, path, *, launcher=scan.launch, selectors=None):
        self.key = key
        self.path = Path(path)
        self.launcher = launcher
        self.selectors = selectors
        self.state = "off"  # opening | ready | busy | closing | off
        self.problem = ""  # "" | signin | check
        self.loaded_at = 0.0
        self.beat_at = 0.0
        self._lock = threading.Lock()
        self._queue = queue.Queue()
        self._thread = None
        self._reason = ""
        self._reload_asked = False
        self._opened_at = 0.0
        self._page = None
        self._context = None
        self._collector = None
        self._sel = None

    # -- called from other threads ------------------------------------------

    def start(self):
        with self._lock:
            if self._thread is not None:
                return
            self.state = "opening"
            self._thread = threading.Thread(
                target=self._main, name="nyro-warm", daemon=True
            )
            self._thread.start()

    def run(self, job, should_stop, timeout):
        """Run `job(page, context, sel, should_stop, ids, window)` on the owner
        thread and return its result (or raise its exception).

        Waits up to `timeout` seconds for the job to start (the window may still
        be opening); after that it waits for the job to end."""
        item = _Job(job, should_stop)
        with self._lock:
            if self.state in ("closing", "off") or self._reason:
                raise WarmUnavailable("The warm window is not open.")
            self._queue.put(item)
        item.started.wait(timeout)
        with item.lock:
            if not item.started.is_set():
                item.cancelled = True
                raise WarmUnavailable("The warm window was not ready in time.")
        item.done.wait()
        if item.error is not None:
            raise item.error
        return item.result

    def close(self, reason):
        """Ask for a plain close. While a job runs it happens right after it."""
        with self._lock:
            if self._thread is None or self.state == "off" or self._reason:
                return
            self._reason = reason
            if self.state != "busy":
                self.state = "closing"
        self._queue.put(_WAKE)

    def reload(self):
        """Ask for a reload of the Messages page; done between jobs."""
        with self._lock:
            if self.state != "ready":
                return
            self._reload_asked = True
        self._queue.put(_WAKE)

    def join(self, timeout=None):
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    # -- the owner thread ---------------------------------------------------

    def _close_asked(self):
        return bool(self._reason)

    def _main(self):
        reason = ""
        try:
            from playwright.sync_api import sync_playwright  # noqa: PLC0415

            with sync_playwright() as pw:
                try:
                    self._open(pw)
                    self._serve()
                finally:
                    self._close_context()
        except scan.SignInNeeded:
            if not self._reason:  # a close asked while opening is no failure
                self._fail("signin")
        except Exception:  # noqa: BLE001 - any window trouble ends in a cold path
            if not self._reason:
                self._fail("check")
        finally:
            with self._lock:
                reason = self._reason or "check"
                self.state = "off"
            self._drain()
            if self._opened_at:
                _log(
                    f"Nyro warm window closed ({reason}) after "
                    f"{round(time.monotonic() - self._opened_at)} s"
                )

    def _fail(self, reason):
        with self._lock:
            if reason in ("signin", "check"):
                self.problem = self.problem or reason  # the first one is kept
            if not self._reason:
                self._reason = reason
            if self.state != "busy":
                self.state = "closing"

    def _close_context(self):
        context, self._context = self._context, None
        self._page = None
        if context is None:
            return
        try:
            context.close()
        except Exception:  # noqa: BLE001, S110 - closing must never raise
            pass

    def _drain(self):
        """Answer every job that will never run."""
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                return
            if isinstance(item, _Job):
                item.error = WarmUnavailable("The warm window closed.")
                item.started.set()
                item.done.set()

    def _open(self, pw):
        began = time.monotonic()
        self._sel = sel = self.selectors or scan.load_selectors()
        context = self.launcher(pw, self.path, background=True)
        self._context = context
        page = context.pages[0] if context.pages else context.new_page()
        self._page = page
        self._collector = collector = scan.IdCollector()
        page.on("response", collector.on_response)

        page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000)
        scan.wait_for_chats(
            page,
            context,
            sel,
            self._close_asked,
            self._say_login(context, sel),
            wait=OPEN_WAIT_S,
        )
        now = time.monotonic()
        self.loaded_at = now
        self._opened_at = now
        with self._lock:
            if not self._reason:
                self.state = "ready"
        _log(f"Nyro warm window opened in {round(now - began)} s")

    def _serve(self):
        while True:
            if self._reason:
                return
            try:
                item = self._queue.get(timeout=1)
            except queue.Empty:
                continue
            if self._reason:
                self._queue.put(item)  # drained once the window is off
                return
            if self._reload_asked:
                self._reload_asked = False
                self._reload()
            if isinstance(item, _Job):
                self._run_job(item)

    def _reload(self):
        sel, page, context = self._sel, self._page, self._context
        try:
            page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000)
            scan.wait_for_chats(
                page, context, sel, self._close_asked, self._say_login(context, sel)
            )
            self.loaded_at = time.monotonic()
        except scan.SignInNeeded:
            self._fail("signin")
        except Exception:  # noqa: BLE001
            self._fail("check")

    @staticmethod
    def _say_login(context, sel):
        def say(phase):
            if phase == "login" and not scan._signed_in(context, sel):
                raise scan.SignInNeeded("Sign in needed.")

        return say

    def _healthy(self):
        """None when the window can take a job, else the reason to close."""
        page, context, sel = self._page, self._context, self._sel
        try:
            if page is None or page.is_closed():
                return "check"
            # TikTok may drop the query part of the address it was sent to
            if not page.url.startswith(sel.MESSAGES_URL.split("?")[0]):
                return "check"
            if not scan._signed_in(context, sel):
                return "signin"
            if not page.locator(sel.CHAT_ROW).count():
                return "check"
        except Exception:  # noqa: BLE001 - a dead page is just unhealthy
            return "check"
        return None

    def _run_job(self, item):
        with item.lock:
            if item.cancelled:
                return
            item.started.set()
        problem = self._healthy()
        if problem is None and time.monotonic() - self.loaded_at > STALE_S:
            self._reload()
            problem = self._healthy() if not self._reason else "check"
        if problem is not None:
            self._fail(problem)
            item.error = WarmUnavailable("The warm window is not healthy.")
            item.done.set()
            return
        with self._lock:
            self.state = "busy"
        try:
            item.result = item.func(
                self._page,
                self._context,
                self._sel,
                item.should_stop,
                self._collector.ids,
                self,
            )
        except scan.SignInNeeded as exc:
            item.error = exc
            self._fail("signin")
        except scan.ScanError as exc:
            item.error = exc
        except BaseException as exc:  # noqa: BLE001 - handed back to the caller
            item.error = exc
            self._fail("check")
        finally:
            with self._lock:
                self.state = "closing" if self._reason else "ready"
            item.done.set()


class WarmPool:
    """Which window is open: at most one, for the profile of the last heartbeat."""

    def __init__(
        self,
        *,
        profile_dir,
        is_busy,
        make_window=WarmWindow,
        clock=time.monotonic,
    ):
        self._profile_dir = profile_dir  # key -> folder
        self._is_busy = is_busy
        self._make_window = make_window
        self._clock = clock
        self._lock = threading.RLock()
        self._windows = {}
        self._problems = {}  # profile -> "signin" | "check" until cleared
        self._wanted = None
        self._started = False
        self._shut = False  # after close_all: nothing opens until resume()

    # -- bookkeeping --------------------------------------------------------

    def _reap(self):
        for profile, window in list(self._windows.items()):
            if window.state == "off":
                del self._windows[profile]
                if window.problem:
                    self._problems.pop(profile, None)
                    self._problems[profile] = window.problem
                    while len(self._problems) > MAX_PROBLEMS:
                        del self._problems[next(iter(self._problems))]

    def state(self):
        with self._lock:
            self._reap()
            entries = [
                {"profile": p, "state": w.state, "problem": w.problem}
                for p, w in self._windows.items()
            ]
            entries.extend(
                {"profile": p, "state": "off", "problem": problem}
                for p, problem in self._problems.items()
                if p not in self._windows
            )
            return entries

    def clear_problem(self, profile):
        with self._lock:
            self._problems.pop(profile, None)

    # -- heartbeat and timers -----------------------------------------------

    def beat(self, profile):
        """The owner is on the site: note it, open the wanted window if allowed."""
        with self._lock:
            now = self._clock()
            self._wanted = profile
            window = self._windows.get(profile)
            if window is not None and window.state != "off":
                window.beat_at = now
        self.tick()
        return self.state()

    def tick(self):
        with self._lock:
            self._reap()
            now = self._clock()
            for profile, window in self._windows.items():
                if profile != self._wanted:
                    window.close("asked")
                elif window.state == "ready":
                    if now - window.beat_at > IDLE_PLUGGED_S:
                        window.close("idle")
                    elif now - window.loaded_at > STALE_S:
                        window.reload()
                elif window.state == "opening":
                    if now - window.beat_at > IDLE_PLUGGED_S:
                        window.close("idle")
            wanted = self._wanted
            if (
                wanted is not None
                and not self._shut
                and not self._windows
                and wanted not in self._problems
                and not self._is_busy()
            ):
                window = self._make_window(wanted, self._profile_dir(wanted))
                window.beat_at = now
                self._windows[wanted] = window
                window.start()

    def start(self):
        """Run tick() every TICK_S in a daemon thread."""
        with self._lock:
            if self._started:
                return
            self._started = True

        def loop():
            while True:
                time.sleep(TICK_S)
                try:
                    self.tick()
                except Exception:  # noqa: BLE001, S110 - the timer must not die
                    pass

        threading.Thread(target=loop, name="nyro-warm-tick", daemon=True).start()

    # -- jobs ---------------------------------------------------------------

    def run_in(self, profile, job, should_stop):
        """Run `job` in the profile's window. Raises WarmUnavailable when there is
        no healthy window; then no window for that profile is open."""
        with self._lock:
            self._reap()
            window = self._windows.get(profile)
        if window is None:
            raise WarmUnavailable("No warm window.")
        if window.state == "closing":
            self._finish(window)
            raise WarmUnavailable("The warm window closed.")
        try:
            return window.run(job, should_stop, OPEN_WAIT_S)
        except WarmUnavailable:
            window.close("check")
            self._finish(window)
            raise

    @staticmethod
    def _finish(window):
        """Wait for a window to be gone, or fail the run."""
        window.join(CLOSE_WAIT_S)
        if window.state != "off":
            raise scan.ScanError(CLOSING_TEXT)

    # -- closing ------------------------------------------------------------

    def close(self, profile=None):
        """Ask the profile's window (or all) to close. Returns how many were asked."""
        count = 0
        with self._lock:
            if profile is None or profile == self._wanted:
                self._wanted = None
            for key, window in list(self._windows.items()):
                if (profile is None or key == profile) and window.state != "off":
                    window.close("asked")
                    count += 1
        return count

    def wait_closed(self, profile=None, wait_s=CLOSE_WAIT_S):
        """True when no window for the profile (or none at all) is left."""
        deadline = time.monotonic() + wait_s
        with self._lock:
            windows = [
                w for k, w in self._windows.items() if profile is None or k == profile
            ]
        for window in windows:
            window.join(max(0.0, deadline - time.monotonic()))
        return all(w.state == "off" for w in windows)

    def resume(self):
        """Allow windows again after close_all (an update that did not restart)."""
        with self._lock:
            self._shut = False

    def close_all(self, wait_s):
        """Close every window and open none until resume() (quit, update)."""
        with self._lock:
            self._shut = True
            self._wanted = None
            windows = list(self._windows.values())
        for window in windows:
            window.close("quit")
        deadline = time.monotonic() + wait_s
        for window in windows:
            window.join(max(0.0, deadline - time.monotonic()))
