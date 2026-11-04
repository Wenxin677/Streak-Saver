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
MAX_STREAK_DAYS = 9999  # the most the picker accepts


def local_now(schedule, now=None):
    return (now or timezone.now()).astimezone(zoneinfo.ZoneInfo(schedule.timezone))


def pending(account, day):
    """Streak chats that still need the message for `day` (the laptop sends to
    the chats the owner picked, whenever they were read)."""
    chats = list(
        Conversation.objects.filter(
            account=account, streak_days__gt=0, send_paused=False, removed=False
        )
    )
    # Today's sends for all of them in one query, not two queries per chat:
    # every page runs this, so it sets how fast the tabs switch.
    done, failures = set(), {}
    for chat_id, status in Send.objects.filter(
        conversation__in=chats, day=day
    ).values_list("conversation_id", "status"):
        if status == Send.Status.FAILED:
            failures[chat_id] = failures.get(chat_id, 0) + 1
        else:
            done.add(chat_id)
    return [
        chat
        for chat in chats
        if chat.pk not in done and failures.get(chat.pk, 0) < MAX_TRIES
    ]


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
            ok = status != Send.Status.FAILED
            # The streak grows by one for the first good send of a chat each day,
            # so pressing Send now again the same day does not count twice.
            first_today = ok and not (
                Send.objects.filter(conversation=chat, day=day)
                .exclude(status=Send.Status.FAILED)
                .exists()
            )
            Send.objects.create(
                conversation=chat,
                day=day,
                status=status,
                error=error,
                streak_days=chat.streak_days,
            )
            made += 1
            if ok:
                changed = []
                if chat.awaiting_reply:
                    chat.awaiting_reply = False
                    changed.append("awaiting_reply")
                if first_today and 0 < chat.streak_days < MAX_STREAK_DAYS:
                    chat.streak_days += 1
                    changed.append("streak_days")
                if changed:
                    chat.save(update_fields=changed)
    return made


def schedule_for(account):
    """The account's Schedule row, created on first use. It holds the send
    settings (kind, emoji, time zone) that Send now uses."""
    schedule, _ = Schedule.objects.get_or_create(
        account=account, defaults={"timezone": "UTC"}
    )
    return schedule
