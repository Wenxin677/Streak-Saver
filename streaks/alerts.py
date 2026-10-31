"""Telegram alerts for things that need the owner.

Connected to Django signals in StreaksConfig.ready(), so the services that
cause these events are unchanged. Each alert is sent after the transaction
commits, once per account, kind and key per UTC day.
"""

import hashlib

from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from core import notify
from inbox.models import Conversation, TikTokAccount
from streaks import services
from streaks.models import Send

DEDUPE_SECONDS = 26 * 3600


def _first_today(account_pk, kind, key):
    """True the first time this alert is asked for today (UTC)."""
    day = timezone.now().date().isoformat()
    return cache.add(f"alert:{account_pk}:{kind}:{key}:{day}", True, DEDUPE_SECONDS)


def alert(account_pk, kind, key, text):
    """Send `text` after commit, unless off or already sent today."""
    if not notify.is_configured():
        return

    def _send():
        if _first_today(account_pk, kind, key):
            notify.send(text)

    transaction.on_commit(_send)


@receiver(post_save, sender=TikTokAccount, dispatch_uid="alert_account_error")
def account_error(sender, instance, update_fields=None, **kwargs):
    if not (update_fields and "last_error" in update_fields and instance.last_error):
        return
    digest = hashlib.sha256(instance.last_error.encode()).hexdigest()[:16]
    alert(instance.pk, "error", digest, f"Streak Saver: {instance.last_error}")


@receiver(pre_save, sender=Conversation, dispatch_uid="alert_remember_streak")
def remember_streak(sender, instance, **kwargs):
    instance._old_streak_days = None
    if instance.pk:
        instance._old_streak_days = (
            Conversation.objects.filter(pk=instance.pk)
            .values_list("streak_days", flat=True)
            .first()
        )


@receiver(post_save, sender=Conversation, dispatch_uid="alert_streak_lost")
def streak_lost(sender, instance, created, **kwargs):
    old = getattr(instance, "_old_streak_days", None)
    if created or not old or instance.streak_days != 0:
        return
    alert(
        instance.account_id,
        "lost",
        instance.pk,
        f"Streak lost with {instance.name} (was {old} days).",
    )


@receiver(post_save, sender=Send, dispatch_uid="alert_send_failing")
def send_failing(sender, instance, created, **kwargs):
    if not created or instance.status != Send.Status.FAILED:
        return
    failed = Send.objects.filter(
        conversation=instance.conversation_id,
        day=instance.day,
        status=Send.Status.FAILED,
    ).count()
    if failed < services.MAX_TRIES:
        return
    conversation = instance.conversation
    alert(
        conversation.account_id,
        "failing",
        conversation.pk,
        f"Couldn't send to {conversation.name} {services.MAX_TRIES} times today. "
        "The streak may end.",
    )
