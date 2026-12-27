"""Hidden TikTok windows kept open, one per linked account (up to a cap), so a
read or a send skips the browser launch.

Playwright's sync API must be used from the thread that started it, so every
window runs in its own daemon thread. That thread starts Playwright, opens the
window, and then runs the jobs other threads hand it through a queue, one at a
time. The pool decides when a window opens and closes (the helper keeps the idle
clock); a window never closes or reloads while a job runs.

Anything wrong with a window before a job's real work starts raises
WarmUnavailable, and the caller runs the ordinary cold launch instead. Nothing
here logs a profile key, a name, an address, a cookie or a token.
"""

import contextlib
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path

try:
    from laptop import scan, sender
except ImportError:  # run as `python laptop/helper.py`
    import scan
    import sender

IDLE_PLUGGED_S = 600  # no heartbeat for this long: close the window
IDLE_BATTERY_S = 180  # the same, on battery
LOW_BATTERY = 0.20  # on battery below this level: no window is kept
MODES = ("auto", "full", "min")  # the owner's power choice
STALE_S = 900  # a page loaded this long ago is reloaded between jobs
OPEN_WAIT_S = 60  # chat rows must show within this
TICK_S = 5
CLOSE_WAIT_S = 20
ON_SITE_S = 75  # a heartbeat this recent means the owner is on the site

MAX_WARM_WINDOWS = 3  # each window is its own browser: about 300-600 MB (estimate)
MAX_WARM_ACCOUNTS = 5  # the accounts a beat may list (inbox.services.MAX_ACCOUNTS)
OPEN_GAP_S = 20  # between one window ready (or failed) and the next one starting
CLOSE_GAP_S = 3  # between two closes of unwanted windows

MAX_PROBLEMS = 8  # profiles remembered as signed out or broken

KEPT_FULL_S = 120  # a full read this recent, untouched, answers a full request
TOP_SIGNAL_MIN_S = 30  # at most one seq rise this often
TOP_ROWS = 5  # the rows at the top of the list the watch looks at
OPENING_READ_WAIT_S = 120  # a job queued behind the opening read may wait this long

CLOSING_TEXT = "Nyro is closing the TikTok window. Try again in a minute."

# Counts changes in the first TOP_ROWS rows of the chat list (or a row added or
# removed). Called as page.evaluate(TOP_WATCH, [list css, row css, TOP_ROWS]).
# One observer per page: a second call keeps it, unless the list element was
# replaced. Returns false and does nothing without a list. The state lives in one
# non-enumerable property of the page's window with a neutral name.
TOP_WATCH = """([listCss, rowCss, top]) => {
  const list = document.querySelector(listCss);
  if (!list) { return false; }
  let st = window.__lw;
  if (!st) {
    st = { n: 0, o: null, l: null };
    Object.defineProperty(window, '__lw', {
      value: st, enumerable: false, configurable: true,
    });
  }
  if (st.o) {
    if (st.l === list) { return true; }
    st.o.disconnect();
  }
  const isRow = (node) =>
    node.nodeType === 1 && (node.matches(rowCss) || !!node.querySelector(rowCss));
  const observer = new MutationObserver((records) => {
    const rows = Array.from(list.querySelectorAll(rowCss)).slice(0, top);
    for (const record of records) {
      const nodes = [...record.addedNodes, ...record.removedNodes];
      if (record.type === 'childList' && nodes.some(isRow)) {
        st.n += 1;
        continue;
      }
      const at = record.target.nodeType === 1
        ? record.target : record.target.parentElement;
      const row = at ? at.closest(rowCss) : null;
      if (row && rows.includes(row)) { st.n += 1; }
    }
  });
  observer.observe(list, { childList: true, subtree: true, characterData: true });
  st.o = observer;
  st.l = list;
  return true;
}"""
TOP_COUNT = "() => (window.__lw && window.__lw.n) || 0"

# Held by every read that fills scan.LAST_STATS (the opening read, a warm read job,
# a cold read), so one read's numbers are never cleared by another read.
READ_GATE = threading.Lock()


class WarmUnavailable(Exception):
    """No healthy window; the caller uses the cold path."""


@contextlib.contextmanager
def read_gate(should_stop):
    """Hold READ_GATE; give up with a ScanError when a stop or close is asked."""
    while not READ_GATE.acquire(timeout=1):
        if should_stop():
            raise scan.ScanError("Stopped from the Settings page.")
    try:
        yield
    finally:
        READ_GATE.release()


def _copy_stats(stats):
    out = dict(stats)
    if isinstance(out.get("times"), dict):
        out["times"] = dict(out["times"])
    return out


def _top_count(page):
    """The page's change counter, or None when it cannot be read."""
    try:
        value = page.evaluate(TOP_COUNT)
    except Exception:  # noqa: BLE001 - a dead page is found by the next job
        return None
    return value if type(value) is int else None


def read_job(*, known=None, quick=False, found=None, say=None, stats_out=None):
    """A job for WarmWindow.run that reads the chat list in the open page.

    A full read (not quick) is answered from the window's kept list when that is
    fresh; otherwise the page is read (T03's quick read when `quick`) and, when
    the read went to the end, the result replaces the kept list. A quick read
    that stopped early never replaces it. When `stats_out` is a dict, the read's
    stats (a copy, taken while the read gate is held) are left in
    stats_out["stats"]."""

    def job(page, context, sel, should_stop, ids, window):
        began = window.clock()
        try:
            if not quick and window.kept_is_fresh(_top_count(page)):
                chats = [dict(c) for c in window.kept]
                stats = _copy_stats(window.kept_stats or {})
                word = "kept"
            else:
                chats, stats = _read(
                    page, context, sel, should_stop, ids, known, quick, found, say
                )
                word = "quick" if stats.get("partial") else "full"
                kept_now = stats.get("partial") is False
                if kept_now:
                    window.keep(chats, stats)
                else:
                    window.jobs_since_kept += 1
                _to_top(page, sel)
                window.top_base = _top_count(page) or 0
                if kept_now:
                    window.kept_count = window.top_base
        except BaseException:
            window.drop_kept()
            raise
        stats.setdefault("times", {})["launch_ms"] = 0  # no browser was launched
        if stats_out is not None:
            stats_out["stats"] = stats
        _log(
            f"Nyro read in the warm window: {word} in {round(window.clock() - began)} s"
        )
        return chats

    job.counts_itself = True  # the window does not add its own job count
    return job


def _to_top(page, sel):
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    try:
        sender.scroll_to_top(page, sel)
    except PlaywrightError as exc:
        raise scan.ScanError(scan.WINDOW_CLOSED) from exc


def _read(page, context, sel, should_stop, ids, known, quick, found, say):
    with read_gate(should_stop):
        _to_top(page, sel)
        chats = scan.read_page(
            page,
            context,
            sel,
            should_stop,
            say or (lambda phase: None),
            ids=ids,
            found=found,
            known=known,
            quick=quick,
        )
        return chats, _copy_stats(scan.LAST_STATS)


def _log(text):
    print(text, flush=True)


@dataclass(frozen=True)
class Policy:
    """What the power state allows. full_power is true when the plugged-in rules
    apply."""

    keep_warm: bool
    full_power: bool
    idle_s: int
    top_refresh: bool


_PLUGGED = Policy(True, True, IDLE_PLUGGED_S, True)
_BATTERY = Policy(True, False, IDLE_BATTERY_S, False)
_LOW = Policy(False, False, IDLE_BATTERY_S, False)


def policy_for(mode, charging, level):
    """The policy for the owner's mode and the laptop's power.

    charging None means the battery could not be read: plugged in for "auto" and
    "full", but "min" always acts on battery. Low battery (not charging and
    level below LOW_BATTERY) keeps no window, in every mode. Otherwise "full"
    acts plugged in, "min" acts on battery, and "auto" follows `charging`."""
    if charging is None:
        return _BATTERY if mode == "min" else _PLUGGED
    if charging is False and level is not None and level < LOW_BATTERY:
        return _LOW
    if mode == "full":
        return _PLUGGED
    if mode == "min":
        return _BATTERY
    return _PLUGGED if charging else _BATTERY


def _power_words(policy):
    if not policy.keep_warm:
        return "low battery"
    return "plugged" if policy.full_power else "battery"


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
        self.pending = 0  # jobs queued or running; a power close waits for 0
        self.clock = time.monotonic  # the owner thread's clock; tests replace it
        self.warming = False  # the opening read is running (the state is busy)
        self.seq = 0  # goes up when the top of the list changed (T08)
        self.top_allowed = False  # set by the pool: may the top check run now
        self.top_base = 0  # the change counter when the list was last seen
        # The last full read, in memory only (never logged, never written)
        self.kept = None
        self.kept_at = 0.0
        self.kept_stats = None
        self.kept_count = None  # the change counter when the kept list was made
        self.jobs_since_kept = 0
        self._settle = False  # after a job: re-base silently until the count holds
        self._settle_seen = None
        self._checked_at = None
        self._signalled_at = None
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
            self.pending += 1
            self._queue.put(item)
        try:
            item.started.wait(timeout)
            if not item.started.is_set() and self.warming:
                item.started.wait(OPENING_READ_WAIT_S)  # behind the opening read
            with item.lock:
                if not item.started.is_set():
                    item.cancelled = True
                    raise WarmUnavailable("The warm window was not ready in time.")
            item.done.wait()
        finally:
            with self._lock:
                self.pending -= 1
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

    def close_if_idle(self, reason):
        """Like close(), but only when no job is queued or running (pending is
        0) and no close is already asked. The check and the close happen under
        one lock, so a job queued in between is never cut off."""
        with self._lock:
            if self.pending > 0 or self._thread is None:
                return
            if self.state in ("closing", "off") or self._reason:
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

    def use_page(self, page):
        """Owner thread only: a send replaced a crashed tab with `page`."""
        self._page = page
        page.on("response", self._collector.on_response)
        self.drop_kept()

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
        self._page_loaded(page, sel)
        with self._lock:
            if not self._reason:
                # the opening read comes first: busy, so never closed during it
                self.state = "busy"
                self.warming = True
        _log(f"Nyro warm window opened in {round(now - began)} s")

    def _page_loaded(self, page, sel):
        """A fresh page: no kept list, a new change counter, a new watch."""
        self.drop_kept()
        self.top_base = 0
        self._start_settle()
        self._install_watch(page, sel)

    @staticmethod
    def _install_watch(page, sel):
        """Idempotent: keeps one observer, re-attaches if the list was replaced."""
        try:
            page.evaluate(TOP_WATCH, [sel.CHAT_LIST, sel.CHAT_ROW, TOP_ROWS])
        except Exception:  # noqa: BLE001, S110 - without a watch only the owner's click reads
            pass

    def _start_settle(self):
        self._settle = True
        self._settle_seen = None

    def _opening_read(self):
        """The first job of a new window: read the whole list once and keep it.
        Nothing is posted; a failure closes the window as a failing job would."""
        crashed = True  # an unexpected error: _main fails the window
        try:
            if not self._reason:
                job = read_job(say=self._say_login(self._context, self._sel))
                job(
                    self._page,
                    self._context,
                    self._sel,
                    self._close_asked,
                    self._collector.ids,
                    self,
                )
            crashed = False
        except scan.SignInNeeded:
            crashed = False
            if not self._reason:
                self._fail("signin")
        except scan.ScanError:
            crashed = False
            if not self._reason:
                self._fail("check")
        finally:
            self._start_settle()
            with self._lock:
                self.warming = False
                if not crashed:
                    self.state = "closing" if self._reason else "ready"

    def _serve(self):
        self._opening_read()
        while True:
            if self._reason:
                return
            try:
                item = self._queue.get(timeout=1)
            except queue.Empty:
                self._idle_check()
                continue
            if self._reason:
                self._queue.put(item)  # drained once the window is off
                return
            if self._reload_asked:
                self._reload_asked = False
                self._reload()
            if isinstance(item, _Job):
                self._run_job(item)

    # -- kept list and top check (owner thread) -------------------------------

    def kept_is_fresh(self, count):
        """True when a full request may be answered from the kept list: a recent,
        untouched full read and a list that did not change (count is the page's
        change counter, None when unreadable)."""
        return (
            self.kept is not None
            and self.clock() - self.kept_at <= KEPT_FULL_S
            and self.jobs_since_kept == 0
            and count is not None
            and count == self.kept_count
        )

    def keep(self, chats, stats):
        self.kept = [dict(c) for c in chats[: scan.MAX_CHATS]]
        self.kept_at = self.clock()
        self.kept_stats = _copy_stats(stats)
        self.kept_count = None  # read_job sets it once the job has scrolled back
        self.jobs_since_kept = 0

    def drop_kept(self):
        self.kept = None
        self.kept_stats = None
        self.kept_count = None
        self.jobs_since_kept = 0

    def _idle_check(self):
        try:
            self.check_top(self.clock())
        except Exception:  # noqa: BLE001, S110 - a dead page is found by the next job
            pass

    def check_top(self, now):
        """Idle only: raise seq when the top of the list changed. No scrolling.

        Runs at most once per TICK_S, only when the pool allows it. After any job
        the checks only re-base the counter until two in a row agree, so the
        list redrawing after our own scroll never signals."""
        if self.state != "ready" or self.warming or not self._queue.empty():
            return
        if self._checked_at is not None and now - self._checked_at < TICK_S:
            return
        self._checked_at = now
        if not self.top_allowed or self._page is None:
            return
        count = _top_count(self._page)
        if count is None:
            return
        if self._settle:
            # our own scrolling redraws the list for a while: re-base silently
            # until two checks in a row read the same count
            self.top_base = count
            if count == self._settle_seen:
                self._settle = False
            self._settle_seen = count
            return
        if count == self.top_base:
            return
        if (
            self._signalled_at is not None
            and now - self._signalled_at < TOP_SIGNAL_MIN_S
        ):
            return  # the change is kept for the next check after the pause
        self.top_base = count
        self._signalled_at = now
        self.seq += 1
        self.jobs_since_kept += 1  # the kept list is out of date
        _log("Nyro top of the list changed")

    def _reload(self):
        sel, page, context = self._sel, self._page, self._context
        self.drop_kept()
        try:
            page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000)
            scan.wait_for_chats(
                page, context, sel, self._close_asked, self._say_login(context, sel)
            )
            self.loaded_at = time.monotonic()
            self._page_loaded(page, sel)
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
            if not getattr(item.func, "counts_itself", False):
                self.jobs_since_kept += 1  # a send: the kept list is no longer fresh
            self._install_watch(self._page, self._sel)  # idempotent
            self._start_settle()
            with self._lock:
                self.state = "closing" if self._reason else "ready"
            item.done.set()


class WarmPool:
    """Which windows are open: one per linked account, up to MAX_WARM_WINDOWS.

    The beat says which accounts exist and which one is in use; wanted() turns
    that and the power policy into the profiles to keep. tick() moves one step
    at a time towards it: closes first, one per CLOSE_GAP_S, then one open at a
    time, OPEN_GAP_S apart. Several accounts open at once is untested on TikTok,
    which is why the steps are slow and the cap is small."""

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
        self._active = None  # the account in use; None until a beat (or after close)
        self._accounts = []  # linked accounts of the last beat, active first
        self._all_on_battery = False
        self._last_beat = 0.0  # the idle clock, shared by every window
        self._opening = None  # profile of the window this pool started opening
        self._gap_from = None  # when that open became ready or ended
        self._closed_at = None  # when tick last closed an unwanted window
        self._started = False
        self._shut = False  # after close_all: nothing opens until resume()
        self._policy = policy_for("auto", None, None)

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
                {"profile": p, "state": w.state, "problem": w.problem, "seq": w.seq}
                for p, w in self._windows.items()
            ]
            entries.extend(
                {"profile": p, "state": "off", "problem": problem, "seq": 0}
                for p, problem in self._problems.items()
                if p not in self._windows
            )
            return entries

    def clear_problem(self, profile):
        with self._lock:
            self._problems.pop(profile, None)

    def _has_problem(self, profile):
        window = self._windows.get(profile)
        return profile in self._problems or (
            window is not None and bool(window.problem)
        )

    def wanted(self):
        """The profiles to keep warm, in the order they open. Empty when the
        policy keeps none. The account in use comes first and keeps its slot;
        the others follow when plugged in (or by the owner's choice on
        battery); a profile with a problem is left out; at most
        MAX_WARM_WINDOWS."""
        with self._lock:
            policy = self._policy
            if not policy.keep_warm:
                return []
            order = [self._active] if self._active is not None else []
            if policy.full_power or self._all_on_battery:
                order.extend(a for a in self._accounts if a != self._active)
            order = [p for p in order if not self._has_problem(p)]
            return order[:MAX_WARM_WINDOWS]

    # -- heartbeat and timers -----------------------------------------------

    @property
    def policy(self):
        """The policy of the last beat (plugged in, auto, before any beat)."""
        with self._lock:
            return self._policy

    def beat(
        self, profile, *, power=None, mode="auto", accounts=None, all_on_battery=False
    ):
        """The window list after a beat; see beat_with_policy."""
        return self.beat_with_policy(
            profile,
            power=power,
            mode=mode,
            accounts=accounts,
            all_on_battery=all_on_battery,
        )[0]

    def beat_with_policy(
        self, profile, *, power=None, mode="auto", accounts=None, all_on_battery=False
    ):
        """Returns (window list, the policy this beat computed).

        The owner is on the site: note it, then let tick() take a step.

        `power` is None (unreadable) or a (charging, level) tuple: charging is
        True, False or None, level a number from 0 to 1 or None. `mode` is one of
        MODES. `accounts` is the linked accounts' profile keys (None: only
        `profile`); `profile`, the account in use, always comes first. The
        caller has validated all of these. Only a change of policy is logged,
        as fixed words; the level never is."""
        charging, level = power if power is not None else (None, None)
        order = [profile]
        order.extend(a for a in dict.fromkeys(accounts or ()) if a != profile)
        with self._lock:
            now = self._clock()
            policy = policy_for(mode, charging, level)
            if _power_words(policy) != _power_words(self._policy):
                _log(f"Nyro power: {_power_words(policy)}")
            self._policy = policy
            self._active = profile
            self._accounts = order
            self._all_on_battery = bool(all_on_battery)
            self._last_beat = now
            for window in self._windows.values():
                if window.state != "off":
                    window.beat_at = now
            self._set_top_allowed(now)
        self.tick()
        return self.state(), policy

    def tick(self):
        with self._lock:
            self._reap()
            now = self._clock()
            policy = self._policy
            self._set_top_allowed(now)
            self._note_open_done(now)
            for window in self._windows.values():
                if window.state in ("ready", "opening"):
                    # a busy window is never closed here; close() also waits
                    # for a job that starts in between
                    if not policy.keep_warm:
                        window.close_if_idle("power")  # a waiting job goes first
                    elif now - window.beat_at > policy.idle_s:
                        window.close("idle")
                    elif window.state == "ready" and now - window.loaded_at > STALE_S:
                        window.reload()
            wanted = self.wanted()
            # closes before opens, one per CLOSE_GAP_S; a busy window or one with
            # a queued job stays until it is done
            unwanted = [
                p
                for p, w in self._windows.items()
                if p not in wanted and w.state in ("ready", "opening") and not w.pending
            ]
            if unwanted:
                if self._closed_at is None or now - self._closed_at >= CLOSE_GAP_S:
                    self._windows[unwanted[0]].close_if_idle("asked")
                    self._closed_at = now
                return
            self._open_next(now, wanted)

    def _set_top_allowed(self, now):
        """Tell each window whether its top check may run: the account in use,
        on the site, with a policy that allows the top refresh. The owner threads
        never read pool state."""
        on_site = now - self._last_beat <= ON_SITE_S
        for key, window in self._windows.items():
            window.top_allowed = bool(
                self._policy.top_refresh and key == self._active and on_site
            )

    @staticmethod
    def _still_opening(window):
        return window.state == "opening" or window.warming

    def _note_open_done(self, now):
        """Start the gap when the window being opened (and its opening read) is
        ready or gone."""
        if self._opening is None:
            return
        window = self._windows.get(self._opening)
        if window is None or not self._still_opening(window):
            self._opening = None
            self._gap_from = now

    def _open_next(self, now, wanted):
        """Open the first wanted profile that has no window, if allowed."""
        if not self.policy.keep_warm or self._shut:
            return
        if len(self._windows) >= MAX_WARM_WINDOWS:
            return
        if any(self._still_opening(w) for w in self._windows.values()):
            return
        # one window after another, OPEN_GAP_S apart, also after a failed open
        # (a signed-out or captcha account must not be followed at once)
        if self._gap_from is not None and now - self._gap_from < OPEN_GAP_S:
            return
        profile = next((p for p in wanted if p not in self._windows), None)
        if profile is None or self._is_busy():
            return
        window = self._make_window(profile, self._profile_dir(profile))
        window.beat_at = self._last_beat
        self._windows[profile] = window
        self._opening = profile
        self._set_top_allowed(now)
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
            # not warm again until the next beat
            if profile is None:
                self._active = None
                self._accounts = []
            else:
                if profile == self._active:
                    self._active = None
                self._accounts = [a for a in self._accounts if a != profile]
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
            self._gap_from = None
            self._opening = None

    def close_all(self, wait_s):
        """Close every window and open none until resume() (quit, update)."""
        with self._lock:
            self._shut = True
            self._gap_from = None  # the first open after a restart is immediate
            self._opening = None
            self._active = None
            self._accounts = []
            windows = list(self._windows.values())
        for window in windows:
            window.close("quit")
        deadline = time.monotonic() + wait_s
        for window in windows:
            window.join(max(0.0, deadline - time.monotonic()))
