"""The daily send, as far as the server is concerned: who has a streak, who
still needs today's message, and the log of what the laptop sent.

The server never sends anything itself. The laptop helper does (see
laptop/sender.py) and the page reports the result to `record_laptop_sends`.

Rules (each is covered by a test):
- Send now can be pressed any number of times a day; every streak chat is
  offered each time.
- The streak grows by one only for a chat's first good send of a local day.
- A paused chat is left out.
"""

import datetime
import zoneinfo

from django.db import transaction
from django.utils import timezone

from inbox.adapters.base import EMOJI
from inbox.models import Conversation
from streaks.models import Schedule, Send

MAX_TRIES = 3  # failed sends per chat per day that raise the alert
MAX_STREAK_DAYS = 9999  # the most the picker accepts


def local_now(schedule, now=None):
    return (now or timezone.now()).astimezone(zoneinfo.ZoneInfo(schedule.timezone))


def pending(account, day):
    """Streak chats Send now sends to: every streak chat that is not paused or
    removed. It can be pressed more than once a day; `day` is kept for callers
    that pass today's date."""
    return list(
        Conversation.objects.filter(
            account=account, streak_days__gt=0, send_paused=False, removed=False
        )
    )


def send_all_context(account):
    """What the one-button Send now needs: the @names of the streak chats to
    send to, and whether the message is the emoji (the default)."""
    schedule = schedule_for(account)
    day = local_now(schedule).date()
    todo = pending(account, day)
    return {
        "send_handles": [chat.handle for chat in todo],
        "emoji_only": schedule.kind == EMOJI,
    }


def pet_mood(replied, waiting):
    """How the dashboard pet feels about today, from the streak chats sent to
    and those still waiting: (mood, heat). Heat runs from 0 (asleep, nothing
    sent) to 1 (all sent) and drives the 3D pet in streak-pet.js."""
    if replied and not waiting:
        return "happy", 1.0
    if waiting and not replied:
        return "asleep", 0.0
    if not replied:
        return "idle", 0.5
    return "chilly", 0.35 + 0.4 * replied / (replied + waiting)


# Nyro grows with the best streak: (days needed, name), lowest first.
PET_LEVELS = (
    (0, "Spark"),
    (7, "Flame"),
    (30, "Blaze"),
    (100, "Inferno"),
    (365, "Legend"),
)


def pet_level(best_streak):
    """Where the best streak puts Nyro: the level's number (0 to 4) and name,
    the next level and the days still to go (none at the top)."""
    index = max(i for i, (days, _) in enumerate(PET_LEVELS) if best_streak >= days)
    level = {
        "index": index,
        "name": PET_LEVELS[index][1],
        "next": None,
        "steps": [
            {"name": name, "reached": i <= index, "current": i == index}
            for i, (_, name) in enumerate(PET_LEVELS)
        ],
    }
    if index + 1 < len(PET_LEVELS):
        floor, (ceiling, name) = PET_LEVELS[index][0], PET_LEVELS[index + 1]
        level["next"] = {
            "name": name,
            "days": ceiling,
            "to_go": ceiling - best_streak,
            "done": best_streak - floor,
            "span": ceiling - floor,
        }
    return level


def week_tracker(chats, today):
    """This calendar week, Monday to Sunday: for each day how many of these
    chats got a good send, and whether it is today or still to come."""
    monday = today - datetime.timedelta(days=today.weekday())
    sunday = monday + datetime.timedelta(days=6)
    sent = {}
    rows = (
        Send.objects.filter(conversation__in=chats, day__gte=monday, day__lte=sunday)
        .exclude(status=Send.Status.FAILED)
        .values_list("day", "conversation_id")
        .distinct()
    )
    for day, _ in rows:
        sent[day] = sent.get(day, 0) + 1
    days = []
    for offset in range(7):
        day = monday + datetime.timedelta(days=offset)
        days.append(
            {
                "letter": day.strftime("%a")[0],
                "name": day.strftime("%A"),
                "count": sent.get(day, 0),
                "today": day == today,
                "future": day > today,
            }
        )
    return days


@transaction.atomic
def record_laptop_sends(account, day, sent, emoji, failed):
    """Log what the laptop sent: lists of handles. Only the account's own streak
    chats count; any other handle is ignored. Returns the number logged.

    All the writes are one transaction, and the chats are locked first
    (`select_for_update`; effective on PostgreSQL, a no-op on SQLite), so two
    reports of the same chat cannot both be "the first good send of the day"."""
    chats = {
        c.handle: c
        for c in Conversation.objects.select_for_update()
        .filter(account=account, handle__in=[*sent, *emoji, *failed])
        .order_by("pk")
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
                if chat.not_found_at is not None:  # it was there after all
                    chat.not_found_at = None
                    changed.append("not_found_at")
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
