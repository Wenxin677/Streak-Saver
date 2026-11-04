"""Every state-changing inbox operation: import the chat list, pick streaks."""

from urllib.parse import urlsplit

from django.db import transaction
from django.utils import timezone

from inbox import streak
from inbox.adapters import Chat
from inbox.models import Conversation, TikTokAccount

# Profile pictures are only taken from TikTok's own image hosts, over https, so
# a bad import cannot make the Streaks page load a picture from anywhere else.
AVATAR_HOSTS = ("tiktokcdn.com", "tiktokcdn-us.com", "tiktokcdn-eu.com")
MAX_AVATAR = 1000


def clean_avatar(value):
    """The picture link if it is a short https link on a TikTok image host, else ""."""
    if not isinstance(value, str) or not value or len(value) > MAX_AVATAR:
        return ""
    try:
        parts = urlsplit(value)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return ""
    ok = (
        parts.scheme == "https"
        and port in (None, 443)
        and not parts.username
        and any(host == h or host.endswith("." + h) for h in AVATAR_HOSTS)
    )
    return value if ok else ""


def account_for(user):
    account, _ = TikTokAccount.objects.get_or_create(owner=user)
    return account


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
        avatar = clean_avatar(chat.avatar)
        if avatar:  # a scan that found no picture keeps the one we have
            defaults["avatar_url"] = avatar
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
    """Apply the owner's answers from the "Which chats have a streak" page.

    `data` holds `streak-<pk>` (ticked = this chat has a streak), `days-<pk>`
    (optional), `group-<pk>` and `waiting-<pk>` per chat. When the form says
    `picker`, the ticks decide; without it (older forms) a number of days above
    zero is the streak. Only the account's own chats are touched. Raises
    ValueError (text safe to show) for a days value that isn't a whole number
    from 0 to 9999; then nothing is saved.
    """
    ticks = "picker" in data
    chats = list(account.conversations.all())
    for chat in chats:
        raw = (data.get(f"days-{chat.pk}") or "").strip()
        if raw and not (raw.isascii() and raw.isdigit() and len(raw) <= 4):
            raise ValueError(
                f"Streak days for {chat.name} must be a number, 0 to 9999."
            )
        days = int(raw) if raw else 0
        if ticks:
            ticked = f"streak-{chat.pk}" in data
            # Ticked without a number: keep the old count, else start at 1.
            days = (days or chat.streak_days or 1) if ticked else 0
        chat.streak_days = days
        chat.streak_manual = days > 0
        chat.is_group = f"group-{chat.pk}" in data
        chat.awaiting_reply = days > 0 and f"waiting-{chat.pk}" in data
    Conversation.objects.bulk_update(
        chats, ["streak_days", "streak_manual", "is_group", "awaiting_reply"]
    )
    return len(chats)


MAX_IMPORT = 200


def import_chats(account, raw):
    """Store the chat list the laptop helper read from TikTok's Messages page.

    `raw` is a list of {handle, name, preview, avatar}; `avatar` is optional and
    dropped unless it is an https link on a TikTok image host. Anything else is
    refused with a ValueError (text safe to show). The page shows no streaks, so
    none are set here; the owner ticks them on the next page. Returns the number
    of chats.
    """
    if not isinstance(raw, list) or not raw:
        raise ValueError("No chats came back from TikTok.")
    if len(raw) > MAX_IMPORT:
        raise ValueError("Too many chats.")
    chats = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("The chat list was not understood.")
        handle, name, preview = (
            item.get("handle"),
            item.get("name"),
            item.get("preview", ""),
        )
        if not all(isinstance(v, str) for v in (handle, name, preview)):
            raise ValueError("The chat list was not understood.")
        handle = handle.strip()[:200]
        if not handle:
            raise ValueError("The chat list was not understood.")
        chats.append(
            Chat(
                handle,
                name.strip()[:200] or handle,
                preview.strip()[:300],
                avatar=clean_avatar(item.get("avatar", "")),
            )
        )
    count = _store(account, chats)
    account.connected_at = timezone.now()
    account.save(update_fields=["connected_at"])
    return count
