"""Test connection: run one inbox check in a background thread.

Chromium never starts inside a request. The check itself is
`services.check`, so it takes the same per-account lock as a send (which
checks first) and the two never overlap. The result is already on the
account (`checked_at`, `last_error`, the chats' `seen_at`), so only a
"running" marker and a "busy" note live in the shared cache.
"""

import logging
import threading

from django.core.cache import cache
from django.db import connection

from inbox import services
from inbox.adapters import TikTokError
from inbox.models import TikTokAccount

log = logging.getLogger(__name__)

MARKER_SECONDS = services.CHECK_LOCK_SECONDS  # a dead process frees it by itself
BUSY_NOTE = "A check or a send is already running. Try again in a minute."


def _running_key(account):
    return f"inbox-test-running:{account.pk}"


def _busy_key(account):
    return f"inbox-test-busy:{account.pk}"


def is_running(account):
    return bool(cache.get(_running_key(account)))


def busy_note(account):
    return cache.get(_busy_key(account)) or ""


def start(account):
    """Start a test unless one is going. Returns True if it started."""
    if not account.is_connected:
        return False
    if not cache.add(_running_key(account), True, MARKER_SECONDS):
        return False
    cache.delete(_busy_key(account))
    launcher(account.pk)
    return True


def _in_thread(account_id):
    def target():
        try:
            execute(account_id)
        finally:
            connection.close()  # this thread's own database connection

    threading.Thread(
        target=target, name=f"inbox-test-{account_id}", daemon=True
    ).start()


launcher = _in_thread  # tests swap in a call that runs at once


def execute(account_id, connector=None):
    """Do the check and clear the marker. Never raises."""
    account = TikTokAccount.objects.get(pk=account_id)
    try:
        services.check(account, connector)
    except TikTokError as exc:
        # check() records its own failures on the account; only the
        # "someone else holds the lock" case leaves no trace, so note it.
        if exc.user_message == services.BUSY:
            cache.set(_busy_key(account), BUSY_NOTE, MARKER_SECONDS)
    except Exception:  # noqa: BLE001 - the thread must never die loudly
        log.exception("Test connection failed")
    finally:
        cache.delete(_running_key(account))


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
