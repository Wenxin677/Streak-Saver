from django.conf import settings
from django.db import models


class TikTokAccount(models.Model):
    """The one TikTok account a user connects."""

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tiktok"
    )
    # Fernet-encrypted browser session (Playwright storage state). Only
    # inbox/adapters/ decrypts it; it is never rendered or logged.
    session = models.TextField(blank=True)
    connected_at = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)  # user-safe only

    def __str__(self):
        return f"TikTok of {self.owner}"

    @property
    def is_connected(self):
        return bool(self.session)

    @property
    def needs_reconnect(self):
        """The last check says TikTok signed the session out."""
        return self.is_connected and "signed you out" in self.last_error


class Conversation(models.Model):
    """One chat in the TikTok inbox."""

    account = models.ForeignKey(
        TikTokAccount, on_delete=models.CASCADE, related_name="conversations"
    )
    # How the chat is found again: the contact's @name when TikTok shows it,
    # else the display name.
    handle = models.CharField(max_length=200)
    name = models.CharField(max_length=200)
    preview = models.CharField(max_length=300, blank=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
    unread = models.BooleanField(default=False)
    # Days of the streak, 0 when the chat has none.
    streak_days = models.PositiveIntegerField(default=0)
    seen_at = models.DateTimeField()  # last check that listed this chat
    # The owner ticked this chat to get the daily message. TikTok's web inbox
    # does not show streaks, so the owner chooses the chats.
    keep_alive = models.BooleanField(default=False)
    # The owner left this chat out of the daily message for now.
    send_paused = models.BooleanField(default=False)

    class Meta:
        ordering = ["-streak_days", "-last_message_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["account", "handle"], name="one_conversation_per_handle"
            )
        ]

    def __str__(self):
        return self.name

    @property
    def has_streak(self):
        return self.streak_days > 0
