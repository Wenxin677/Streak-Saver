"""The daily send, as far as the server is concerned: who has a streak, who
still needs today's message, and the log of what the laptop sent.

The server never sends anything itself. The laptop helper does (see
laptop/sender.py) and the page reports the result to `record_laptop_sends`.

Rules (each is covered by a test):
- A chat gets at most one successful send per local day.
- A chat that failed is offered again, up to MAX_TRIES failures a day.
- A paused chat is left out.
"""

import zoneinfo

from django.utils import timezone

from inbox.adapters.base import EMOJI
from inbox.models import Conversation
from streaks.models import Schedule, Send

MAX_TRIES = 3  # failed attempts per chat per day


def local_now(schedule, now=None):
    return (now or timezone.now()).astimezone(zoneinfo.ZoneInfo(schedule.timezone))


def pending(account, day):
    """Streak chats that still need the message for `day` (the laptop sends to
    the chats the owner picked, whenever they were read)."""
    chats = Conversation.objects.filter(
        account=account, streak_days__gt=0, send_paused=False, removed=False
    )
    todo = []
    for chat in chats:
        today = chat.sends.filter(day=day)
        if today.exclude(status=Send.Status.FAILED).exists():
            continue
        if today.filter(status=Send.Status.FAILED).count() >= MAX_TRIES:
            continue
        todo.append(chat)
    return todo


def send_all_context(account):
    """What the one-button Send now needs: the @names of the streak chats not
    sent to today, and whether the message is the emoji (the default)."""
    schedule = schedule_for(account)
    day = local_now(schedule).date()
    todo = pending(account, day)
    return {
        "send_handles": [chat.handle for chat in todo],
        "emoji_only": schedule.kind == EMOJI,
    }


def record_laptop_sends(account, day, sent, emoji, failed):
    """Log what the laptop sent: lists of handles. Only the account's own streak
    chats count; any other handle is ignored. Returns the number logged."""
    chats = {
        c.handle: c
        for c in Conversation.objects.filter(
            account=account, handle__in=[*sent, *emoji, *failed]
        )
    }
    made = 0
    for handles, status, error in (
        (sent, Send.Status.SENT, ""),
        (emoji, Send.Status.SENT_EMOJI, "The sticker failed; the emoji was sent."),
        (failed, Send.Status.FAILED, "The laptop could not send to this chat."),
    ):
        for handle in dict.fromkeys(handles):
            chat = chats.get(handle)
            if chat is None:
                continue
            if status != Send.Status.FAILED and chat.awaiting_reply:
                chat.awaiting_reply = False
                chat.save(update_fields=["awaiting_reply"])
            Send.objects.create(
                conversation=chat,
                day=day,
                status=status,
                error=error,
                streak_days=chat.streak_days,
            )
            made += 1
    return made


def schedule_for(account):
    """The account's Schedule row, created on first use. It holds the send
    settings (kind, emoji, time zone) that Send now uses."""
    schedule, _ = Schedule.objects.get_or_create(
        account=account, defaults={"timezone": "UTC"}
    )
    return schedule
