"""Test connection: run one inbox check in a background thread.

Chromium never starts inside a request. The check itself is
`services.check`, so it takes the same per-account lock as a send (which
checks first) and the two never overlap. The result is already on the
account (`checked_at`, `last_error`, the chats' `seen_at`), so only a
"running" marker and a "busy" note live in the shared cache. A test with
the dry run (`probe=True`) also keeps what the probe found, there.
"""

import logging
import threading

from django.core.cache import cache
from django.db import connection

from core.limits import one_at_a_time
from inbox import services
from inbox.adapters import TikTokError, connector_for
from inbox.models import TikTokAccount

log = logging.getLogger(__name__)

MARKER_SECONDS = services.CHECK_LOCK_SECONDS  # a dead process frees it by itself
BEAT_SECONDS = 15  # how often a running check says it is alive
ALIVE_SECONDS = 60  # a check silent for this long is taken as dead
BUSY_NOTE = "A check or a send is already running. Try again in a minute."


def _running_key(account):
    return f"inbox-test-running:{account.pk}"


def _busy_key(account):
    return f"inbox-test-busy:{account.pk}"


def _probe_key(account):
    return f"inbox-test-probe:{account.pk}"


def is_running(account):
    return bool(cache.get(_running_key(account)))


def busy_note(account):
    return cache.get(_busy_key(account)) or ""


def probe_result(account):
    """What the last dry run found: {'steps': [(label, ok)], 'error': str} or None."""
    return cache.get(_probe_key(account))


def start(account, probe=False):
    """Start a test unless one is going. Returns True if it started.

    With `probe=True` the test also does the dry run (see `execute`). The flag
    rides on the running marker, so `launcher` still takes only the account id.
    """
    if not account.is_connected:
        return False
    if not cache.add(_running_key(account), "probe" if probe else True, MARKER_SECONDS):
        return False
    cache.delete(_busy_key(account))
    cache.delete(_probe_key(account))
    launcher(account.pk)
    return True


def _beat(account_id, stop):
    """While the check lives, keep its marker and locks on a short expiry.

    If the process dies mid-check (a restart, a recycled worker), nothing
    refreshes them and they lapse within ALIVE_SECONDS, so the button does not
    stay on "Checking..." for the whole MARKER_SECONDS. `touch` only extends a
    key that still exists, so a finished check is never brought back.
    """
    keys = (
        f"inbox-test-running:{account_id}",
        f"streak-run:{account_id}",
        f"inbox-check:{account_id}",
    )
    try:
        while not stop.wait(BEAT_SECONDS):
            for key in keys:
                cache.touch(key, ALIVE_SECONDS)
    finally:
        connection.close()  # this thread's own database connection


def _in_thread(account_id):
    probe = cache.get(f"inbox-test-running:{account_id}") == "probe"
    stop = threading.Event()

    def target():
        try:
            execute(account_id, probe=probe)
        finally:
            stop.set()
            connection.close()  # this thread's own database connection

    threading.Thread(
        target=_beat,
        args=(account_id, stop),
        name=f"inbox-beat-{account_id}",
        daemon=True,
    ).start()
    threading.Thread(
        target=target, name=f"inbox-test-{account_id}", daemon=True
    ).start()


launcher = _in_thread  # tests swap in a call that runs at once


def execute(account_id, connector=None, probe=False):
    """Do the check (and the dry run) and clear the marker. Never raises."""
    account = TikTokAccount.objects.get(pk=account_id)
    try:
        # The key a send takes (streaks.services.send_today); inbox must not
        # import streaks, so the string is written out here.
        with one_at_a_time(f"streak-run:{account.pk}", MARKER_SECONDS) as got:
            if got:
                _check_and_probe(account, connector, probe)
            else:
                cache.set(_busy_key(account), BUSY_NOTE, MARKER_SECONDS)
    except Exception:  # noqa: BLE001 - the thread must never die loudly
        log.exception("Test connection failed")
    finally:
        cache.delete(_running_key(account))


def _check_and_probe(account, connector, probe):
    own = None
    try:
        if probe and connector is None:
            try:
                connector = own = connector_for(account)
            except TikTokError:
                connector = None  # check() meets the same error and records it
        services.check(account, connector)
        if probe and connector is not None:
            _probe(account, connector)
    except TikTokError as exc:
        # check() records its own failures on the account; only the
        # "someone else holds the lock" case leaves no trace, so note it.
        if exc.user_message == services.BUSY:
            cache.set(_busy_key(account), BUSY_NOTE, MARKER_SECONDS)
    finally:
        if own is not None:
            own.close()


def _probe(account, connector):
    """Run the dry run and keep what it found. It sends nothing."""
    try:
        found = {"steps": connector.probe(), "error": ""}
    except TikTokError as exc:
        found = {"steps": [], "error": exc.user_message}
    cache.set(_probe_key(account), found, MARKER_SECONDS)


def result(account):
    """What the last finished check found, for the card: a dict or None.

    {'ok': True, 'chats': N, 'streaks': M} or {'ok': False, 'message': ...}.
    """
    if account.checked_at is None:
        return None
    if account.last_error:
        return {"ok": False, "message": account.last_error}
    seen = account.conversations.filter(seen_at=account.checked_at)
    return {
        "ok": True,
        "chats": seen.count(),
        "streaks": seen.filter(streak_days__gt=0).count(),
    }
