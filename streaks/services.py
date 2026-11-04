"""The daily send: who has a streak, who still needs today's message, and the loop.

Rules (each is covered by a test):
- Only chats a fresh check saw with a streak are sent to.
- A chat gets at most one successful send per local day.
- A chat that failed is tried again on the next round, up to MAX_TRIES a day.
- Nothing is sent before the set time, and the check runs first so the list is
  not stale.
"""

import logging
import random
import time
import zoneinfo
from datetime import timedelta

from django.utils import timezone

from core.limits import one_at_a_time
from inbox import services as inbox_services
from inbox.adapters import TikTokError, connector_for
from inbox.adapters.base import EMOJI, STICKER
from inbox.models import Conversation, TikTokAccount
from streaks.models import Schedule, Send

log = logging.getLogger(__name__)

MAX_TRIES = 3  # failed attempts per chat per day
FRESH = timedelta(minutes=10)  # how old a check may be when we send
RETRY_AFTER = timedelta(minutes=5)  # after a failed check, wait before the next
PAUSE_SECONDS = (4.0, 9.0)  # between two sends, so it doesn't look like a bot
RUN_LOCK_SECONDS = 30 * 60


def local_now(schedule, now=None):
    return (now or timezone.now()).astimezone(zoneinfo.ZoneInfo(schedule.timezone))


def is_due(schedule, now=None):
    return schedule.enabled and local_now(schedule, now).time() >= schedule.send_time


def pending(account, day, now=None, fresh=True):
    """Streak chats from a fresh check that still need the message for `day`.

    With `fresh=False` the age of the last check does not matter (the laptop
    sends to the chats the owner picked, whenever they were read)."""
    now = now or timezone.now()
    chats = Conversation.objects.filter(
        account=account, streak_days__gt=0, send_paused=False
    )
    if fresh:
        chats = chats.filter(seen_at__gte=now - FRESH)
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
    todo = pending(account, day, fresh=False)
    return {
        "send_handles": [chat.handle for chat in todo],
        "emoji_only": schedule.kind == EMOJI,
    }


def send_one(schedule, connector, chat, day):
    """Send to one chat and log the result. Returns the Send row."""
    kind, status, error = schedule.kind, Send.Status.SENT, ""
    try:
        try:
            connector.send(chat.handle, kind, schedule.text)
        except TikTokError as exc:
            if kind != STICKER or not schedule.emoji_fallback:
                raise
            log.info("Sticker failed (%s); sending the emoji", exc.user_message)
            connector.send(chat.handle, EMOJI, schedule.text)
            status, error = Send.Status.SENT_EMOJI, exc.user_message
    except TikTokError as exc:
        status, error = Send.Status.FAILED, exc.user_message
    if status != Send.Status.FAILED and chat.awaiting_reply:
        chat.awaiting_reply = False  # we answered: the flame lights up again
        chat.save(update_fields=["awaiting_reply"])
    return Send.objects.create(
        conversation=chat,
        day=day,
        status=status,
        error=error[:300],
        streak_days=chat.streak_days,
    )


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
    """The account's Schedule row, created on first use. It also holds the send
    settings (kind, emoji, fallback) that Send now uses."""
    schedule, _ = Schedule.objects.get_or_create(
        account=account, defaults={"timezone": "UTC"}
    )
    return schedule


def send_today(account, schedule, now=None, connector=None, pause=None):
    """Check the inbox, then send today's message to every chat that needs it.

    The one job behind both the worker and Send now. It does not look at the
    schedule's time or `enabled`; it does keep every other rule: only chats a
    fresh check saw with a streak, one success per chat per local day, failed
    chats retried up to MAX_TRIES, emoji fallback, a pause between sends, and
    one run per account at a time.

    Returns the Send rows made, or None when another run holds the lock.
    Raises TikTokError when the browser or the check fails (recorded on the
    account). `connector` and `pause` exist for tests. A connector made here is
    always closed.
    """
    day = local_now(schedule, now).date()
    with one_at_a_time(f"streak-run:{account.pk}", RUN_LOCK_SECONDS) as got:
        if not got:
            return None
        own = connector is None
        pause = pause if pause is not None else _pause
        made = []
        try:
            connector = connector or connector_for(account)
            inbox_services.check(account, connector)
            for chat in pending(account, day):
                if made:
                    pause()
                made.append(send_one(schedule, connector, chat, day))
        finally:
            if own and connector is not None:
                connector.close()
        return made


def run_account(account, now=None, connector=None, pause=None):
    """The worker's round for one account: send if the schedule says it's time.

    Returns the Send rows made (empty when nothing was due). `connector` and
    `pause` exist for tests.
    """
    schedule = Schedule.objects.filter(account=account).first()
    if schedule is None or not is_due(schedule, now):
        return []
    now = now or timezone.now()
    day = local_now(schedule, now).date()
    if schedule.last_done_day == day:
        return []
    if (
        account.last_error
        and account.checked_at
        and now - account.checked_at < RETRY_AFTER
    ):
        return []
    try:
        made = send_today(account, schedule, now, connector, pause)
    except TikTokError:
        return []  # recorded on the account; a later round tries again
    if made is None:
        return []
    if not pending(account, day):
        schedule.last_done_day = day
        schedule.save(update_fields=["last_done_day"])
    return made


def _pause():
    time.sleep(random.uniform(*PAUSE_SECONDS))  # noqa: S311 - not security


def run_all(now=None):
    made = []
    for account in TikTokAccount.objects.exclude(session="").select_related("schedule"):
        made += run_account(account, now)
    return made
