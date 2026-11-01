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

from core.limits import one_at_a_time, renew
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
RUN_LOCK_SECONDS = 30 * 60  # longest a run may last (see streaks/runs.py)
# The per-account lock is a lease the run renews at every step, so a run that
# died frees it after this long, not after RUN_LOCK_SECONDS. Longer than the
# slowest single step (a page load, a check, a pause).
LOCK_LEASE_SECONDS = 3 * 60


def lock_key(account):
    """The per-account lock a send and a Test connection both take."""
    return f"streak-run:{account.pk}"


def local_now(schedule, now=None):
    return (now or timezone.now()).astimezone(zoneinfo.ZoneInfo(schedule.timezone))


def is_due(schedule, now=None):
    return schedule.enabled and local_now(schedule, now).time() >= schedule.send_time


def pending(account, day, now=None):
    """Streak chats from a fresh check that still need the message for `day`."""
    now = now or timezone.now()
    chats = Conversation.objects.filter(
        account=account,
        streak_days__gt=0,
        seen_at__gte=now - FRESH,
        send_paused=False,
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
    return Send.objects.create(
        conversation=chat,
        day=day,
        status=status,
        error=error[:300],
        streak_days=chat.streak_days,
    )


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
    key = lock_key(account)
    with one_at_a_time(key, LOCK_LEASE_SECONDS) as got:
        if not got:
            return None
        own = connector is None
        inner = pause if pause is not None else _pause

        def pause():
            renew(key, LOCK_LEASE_SECONDS)
            inner()

        made = []
        try:
            connector = connector or connector_for(account)
            inbox_services.check(account, connector)
            for chat in pending(account, day):
                renew(key, LOCK_LEASE_SECONDS)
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
