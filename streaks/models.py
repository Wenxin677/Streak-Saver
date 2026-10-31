import zoneinfo

from django.core.exceptions import ValidationError
from django.db import models

from inbox.adapters.base import EMOJI, STICKER
from inbox.models import Conversation, TikTokAccount


def validate_timezone(value):
    if value not in zoneinfo.available_timezones():
        raise ValidationError(f"{value} is not a known time zone.")


class Schedule(models.Model):
    """When to send the daily message to every chat that has a streak."""

    KIND_CHOICES = [(STICKER, "Sticker"), (EMOJI, "Emoji")]

    account = models.OneToOneField(
        TikTokAccount, on_delete=models.CASCADE, related_name="schedule"
    )
    enabled = models.BooleanField(default=False)
    send_time = models.TimeField(default="18:00")  # in `timezone`
    timezone = models.CharField(
        max_length=64, default="UTC", validators=[validate_timezone]
    )
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default=STICKER)
    # Typed as a message when kind is Emoji, or when a sticker can't be sent
    # and the fallback is on.
    text = models.CharField(max_length=20, default="\U0001f525")
    # A sticker that fails would lose the streak; send the emoji instead (and
    # say so in the log).
    emoji_fallback = models.BooleanField(default=True)
    # The local day whose sends are finished, so the runner stops checking.
    last_done_day = models.DateField(null=True, blank=True, editable=False)

    def __str__(self):
        return f"Schedule of {self.account}"


class Send(models.Model):
    """One try to send the daily message to one chat on one local day."""

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        SENT_EMOJI = "sent_emoji", "Sent as emoji"
        FAILED = "failed", "Failed"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="sends"
    )
    day = models.DateField()  # the local day in the schedule's time zone
    status = models.CharField(max_length=12, choices=Status.choices)
    error = models.CharField(max_length=300, blank=True)  # user-safe only
    streak_days = models.PositiveIntegerField(default=0)  # the streak when sent
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["conversation", "day"])]

    def __str__(self):
        return f"{self.conversation} {self.day} {self.status}"

    @property
    def ok(self):
        return self.status != self.Status.FAILED


class SendRun(models.Model):
    """One press of Send now: its state lives here so a reload or another
    gunicorn worker sees it. Only one may be running per account."""

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    account = models.ForeignKey(
        TikTokAccount, on_delete=models.CASCADE, related_name="send_runs"
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.RUNNING
    )
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    summary = models.CharField(max_length=300, blank=True)  # user-safe only

    class Meta:
        ordering = ["-started_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["account"],
                condition=models.Q(status="running"),
                name="one_running_send_per_account",
            )
        ]

    def __str__(self):
        return f"Send run {self.pk} ({self.status})"

    @property
    def is_running(self):
        return self.status == self.Status.RUNNING
