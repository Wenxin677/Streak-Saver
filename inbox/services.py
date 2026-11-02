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
    known = {c.handle: c for c in Conversation.objects.filter(account=account)}
    for chat in chats:
        days = streak.parse_badge(chat.streak_badge)
        old = known.get(chat.handle)
        manual = bool(old and old.streak_manual)
        if days:
            manual = False  # TikTok's own badge wins over the owner's number
        elif manual:
            days = old.streak_days
        defaults = {
            "name": chat.name,
            "preview": chat.preview,
            "last_message_at": chat.last_at,
            "unread": chat.unread,
            "streak_days": days,
            "streak_manual": manual,
            "seen_at": now,
        }
        if chat.unread and streak.looks_like_video(chat.preview):
            defaults["awaiting_reply"] = True  # cleared by a send or by the owner
        Conversation.objects.update_or_create(
            account=account, handle=chat.handle, defaults=defaults
        )
    if chats:
        # A streak chat missing from a non-empty check has ended or left the list.
        # A streak the owner typed in stays until the owner changes it.
        Conversation.objects.filter(
            account=account, streak_days__gt=0, streak_manual=False
        ).exclude(handle__in=[chat.handle for chat in chats]).update(streak_days=0)
    account.last_error = ""
    account.checked_at = now
    account.save(update_fields=["last_error", "checked_at"])
    return len(chats)


def set_streaks(account, data):
    """Apply the owner's answers from the "Set streaks" page.

    `data` holds `days-<pk>`, `group-<pk>` and `waiting-<pk>` per chat. Only the
    account's own chats are touched. Raises ValueError (text safe to show) for a
    days value that isn't a whole number from 0 to 9999; then nothing is saved.
    """
    chats = list(account.conversations.all())
    for chat in chats:
        raw = (data.get(f"days-{chat.pk}") or "").strip()
        if raw and not (raw.isascii() and raw.isdigit() and len(raw) <= 4):
            raise ValueError(
                f"Streak days for {chat.name} must be a number, 0 to 9999."
            )
        days = int(raw) if raw else 0
        chat.streak_days = days
        chat.streak_manual = days > 0
        chat.is_group = f"group-{chat.pk}" in data
        chat.awaiting_reply = days > 0 and f"waiting-{chat.pk}" in data
    Conversation.objects.bulk_update(
        chats, ["streak_days", "streak_manual", "is_group", "awaiting_reply"]
    )
    return len(chats)
