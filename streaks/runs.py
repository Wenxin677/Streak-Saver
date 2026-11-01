"""Send now: run the daily send once, in a background thread.

The job (`services.send_today`) takes a minute or more, so the view only
creates a `SendRun` row and starts a thread; the page polls the row. State is
in the database, so a reload or another gunicorn worker sees the same run.

Chromium is started only inside `execute` (through the connector) and closed
there in a `finally`, never at import time.

Tests replace `launcher` with a function that calls `execute` at once, so no
test waits on a thread.
"""

import logging
import threading
from datetime import UTC, datetime, timedelta

from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from inbox.adapters import TikTokError
from streaks import services
from streaks.models import Send, SendRun

log = logging.getLogger(__name__)

# A run still "running" after this long is taken to be dead (the process may
# have been restarted) and is reported as failed.
STALE_AFTER = timedelta(minutes=10)


# A run that keeps beating stays alive, but never past when the per-account
# lock expires.
MAX_RUN = timedelta(seconds=services.RUN_LOCK_SECONDS)
BEAT_KEY = "send-run-beat:{}"


def beat(run_id):
    """Record that the run is alive (shared cache, seen by every process)."""
    cache.set(
        BEAT_KEY.format(run_id), timezone.now().timestamp(), 3 * STALE_AFTER.seconds
    )


def _last_beat(run):
    """When the run last beat, as an aware datetime, or None if it never did."""
    stamp = cache.get(BEAT_KEY.format(run.pk))
    if stamp is None:
        return None
    return datetime.fromtimestamp(stamp, tz=UTC)


def expire_stale(account):
    now = timezone.now()
    running = SendRun.objects.filter(
        account=account,
        status=SendRun.Status.RUNNING,
        started_at__lt=now - STALE_AFTER,
    )
    for run in running:
        last = _last_beat(run)
        if run.started_at >= now - MAX_RUN and last and last >= now - STALE_AFTER:
            continue
        SendRun.objects.filter(pk=run.pk, status=SendRun.Status.RUNNING).update(
            status=SendRun.Status.FAILED,
            finished_at=now,
            summary="The send stopped before it finished. Try again.",
        )
        cache.delete(BEAT_KEY.format(run.pk))


def latest(account):
    """The account's newest run (stale ones marked failed first), or None."""
    expire_stale(account)
    return SendRun.objects.filter(account=account).first()


def start(account):
    """Start a run unless one is going. Returns (run, started)."""
    expire_stale(account)
    try:
        with transaction.atomic():
            run = SendRun.objects.create(account=account)
    except IntegrityError:  # another press won the race
        return SendRun.objects.filter(
            account=account, status=SendRun.Status.RUNNING
        ).first(), False
    launcher(run.pk)  # the row is committed by now
    return run, True


def _in_thread(run_id):
    def target():
        try:
            execute(run_id)
        finally:
            connection.close()  # this thread's own database connection

    threading.Thread(target=target, name=f"send-run-{run_id}", daemon=True).start()


launcher = _in_thread


def execute(run_id, connector=None, pause=None):
    """Do the run and record how it ended. Never raises."""
    run = SendRun.objects.select_related("account").get(pk=run_id)
    if not run.is_running:
        return
    account = run.account
    beat(run.pk)
    inner = pause if pause is not None else services._pause

    def paced():
        beat(run.pk)
        inner()

    try:
        schedule = services.schedule_for(account)
        made = services.send_today(account, schedule, None, connector, paced)
        if made is None:
            _finish(run, SendRun.Status.FAILED, "A send is already running.")
        else:
            _finish(
                run, SendRun.Status.DONE, summarize(report(run, schedule, final=True))
            )
    except TikTokError as exc:
        _finish(run, SendRun.Status.FAILED, exc.user_message)
    except Exception:  # noqa: BLE001 - the thread must record any failure
        log.exception("Send now failed")
        _finish(run, SendRun.Status.FAILED, "Something went wrong. See the server log.")


def _finish(run, status, summary):
    cache.delete(BEAT_KEY.format(run.pk))
    # Only a run still marked running: a stale one was already closed.
    SendRun.objects.filter(pk=run.pk, status=SendRun.Status.RUNNING).update(
        status=status, finished_at=timezone.now(), summary=summary[:300]
    )


# What a result row says, by state.
LABELS = {
    "sent": "Sent",
    "sent_emoji": "Sent as emoji",
    "failed": "Failed",
    "skipped": "Skipped",
}


def report(run, schedule, final):
    """One row per chat for this run: what happened, with a safe detail text.

    While the run is going only the sends made so far show. Once `final`,
    chats the run's check saw that are kept alive but did not send to are listed as
    skipped (already sent today, or out of retries).
    """
    account = run.account
    made = {}
    for send in Send.objects.filter(
        conversation__account=account, created_at__gte=run.started_at
    ).select_related("conversation"):
        made.setdefault(send.conversation_id, send)  # newest first: keep the latest
    rows = [
        {
            "name": send.conversation.name,
            "streak": send.streak_days,
            "state": send.status,
            "label": LABELS[send.status],
            "detail": send.error,
        }
        for send in made.values()
    ]
    if final:
        day = services.local_now(schedule).date()
        seen = account.conversations.filter(
            keep_alive=True, seen_at__gte=run.started_at
        ).exclude(pk__in=made)
        for chat in seen:
            today = chat.sends.filter(day=day)
            if today.exclude(status=Send.Status.FAILED).exists():
                detail = "Already sent today."
            elif today.count() >= services.MAX_TRIES:
                detail = f"Failed {services.MAX_TRIES} times today, not trying again."
            else:
                continue
            rows.append(
                {
                    "name": chat.name,
                    "streak": chat.streak_days,
                    "state": "skipped",
                    "label": LABELS["skipped"],
                    "detail": detail,
                }
            )
    return rows


def summarize(rows):
    if not rows:
        return "No chat is ticked to keep alive."
    count = {state: 0 for state in LABELS}
    for row in rows:
        count[row["state"]] += 1
    parts = [
        f"{count['sent']} sent",
        f"{count['sent_emoji']} as emoji",
        f"{count['failed']} failed",
        f"{count['skipped']} skipped",
    ]
    return ", ".join(parts) + "."
