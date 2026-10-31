"""Every state-changing inbox operation: connect, disconnect, check."""

import json
import logging

from django.db import transaction
from django.utils import timezone

from core import crypto
from core.limits import one_at_a_time
from inbox import cookies, streak
from inbox.adapters import TikTokError, connector_for
from inbox.adapters.browser import session_is_valid
from inbox.models import Conversation, TikTokAccount

log = logging.getLogger(__name__)

CHECK_LOCK_SECONDS = 10 * 60  # longer than the slowest check
BUSY = "A check is already running."


def account_for(user):
    account, _ = TikTokAccount.objects.get_or_create(owner=user)
    return account


def connect(account, raw_session):
    """Save an uploaded browser session, encrypted. Raises ValueError (text safe
    to show) for a wrong file and TikTokError when it can't be stored."""
    state = session_is_valid(raw_session)
    try:
        account.session = crypto.encrypt(json.dumps(state))
    except crypto.KeyStorageError as exc:
        raise TikTokError(exc.user_message) from exc
    account.connected_at = timezone.now()
    account.last_error = ""
    account.save(update_fields=["session", "connected_at", "last_error"])


def session_hint(account):
    """'…a1b2' for a connected account, else ''. Never more than four characters
    of the saved sessionid, and never an error: it only decorates the page."""
    if not account.is_connected:
        return ""
    try:
        state = json.loads(crypto.decrypt(account.session))
        found = [
            c.get("value") for c in state["cookies"] if c.get("name") == "sessionid"
        ]
        return cookies.mask(found[0]) if found else ""
    except crypto.KeyStorageError, ValueError, KeyError, TypeError, AttributeError:
        return ""


def disconnect(account):
    account.session = ""
    account.connected_at = None
    account.save(update_fields=["session", "connected_at"])


def check(account, connector=None):
    """Read the TikTok inbox and store it. Returns the number of chats seen.

    Raises TikTokError after recording it on the account. One check per
    account at a time, across processes.
    """
    with one_at_a_time(f"inbox-check:{account.pk}", CHECK_LOCK_SECONDS) as got:
        if not got:
            raise TikTokError(BUSY)
        own = connector is None
        try:
            connector = connector or connector_for(account)
            chats = connector.inbox()
        except TikTokError as exc:
            _record(account, exc.user_message)
            raise
        finally:
            if own and connector is not None:
                connector.close()
        return _store(account, chats)


def _record(account, message):
    account.last_error = message[:300]
    account.checked_at = timezone.now()
    account.save(update_fields=["last_error", "checked_at"])


@transaction.atomic
def _store(account, chats):
    now = timezone.now()
    for chat in chats:
        Conversation.objects.update_or_create(
            account=account,
            handle=chat.handle,
            defaults={
                "name": chat.name,
                "preview": chat.preview,
                "last_message_at": chat.last_at,
                "unread": chat.unread,
                "streak_days": streak.parse_badge(chat.streak_badge),
                "seen_at": now,
            },
        )
    if chats:
        # A streak chat missing from a non-empty check has ended or left the list.
        Conversation.objects.filter(account=account, streak_days__gt=0).exclude(
            handle__in=[chat.handle for chat in chats]
        ).update(streak_days=0)
    account.last_error = ""
    account.checked_at = now
    account.save(update_fields=["last_error", "checked_at"])
    return len(chats)
