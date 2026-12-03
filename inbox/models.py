from django.conf import settings
from django.db import models

# A chat with no known place in TikTok's list goes after every read chat.
UNPLACED = 1_000_000


class TikTokAccount(models.Model):
    """A TikTok account a user connects. A user can link more than one; each keeps
    its own chats, streaks, send settings and laptop browser login."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tiktok_accounts",
    )
    # The owner's name for it ("Main", "Second"). Set from the signed-in @name on
    # each read when Nyro can read it (and no other account uses that name).
    label = models.CharField(max_length=60, default="Main")
    # Which browser folder on the laptop holds this account's TikTok login. Empty
    # is the original folder (the first account); others get a short random key.
    profile = models.CharField(max_length=16, blank=True)
    connected_at = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)  # user-safe only

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.label} ({self.owner})"

    @property
    def linked(self):
        """The laptop helper read the chat list at least once, so the Streaks
        pages have something to show."""
        return self.connected_at is not None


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
    # The owner typed the streak in (TikTok's web page shows none). A badge TikTok
    # does show replaces it; a check without a badge leaves it alone.
    streak_manual = models.BooleanField(default=False)
    # A group chat (set by the owner).
    is_group = models.BooleanField(default=False)
    # They sent something (a video) that the owner has not answered yet: the flame
    # shows grey until a send goes through.
    awaiting_reply = models.BooleanField(default=False)
    seen_at = models.DateTimeField()  # last check that listed this chat
    # The owner left this chat out of the daily message.
    send_paused = models.BooleanField(default=False)
    # The contact's profile picture, as TikTok's CDN link (checked by
    # inbox.services.clean_avatar); empty when the scan found none.
    avatar_url = models.URLField(max_length=1000, blank=True)
    # The owner took this chat off the list (it has no streak). Kept as a row so a
    # later read of TikTok does not bring it back.
    removed = models.BooleanField(default=False)
    # Where the chat was in TikTok's list at the last read (0 is the top). A chat
    # the last read did not list keeps its old place; a chat never read sorts last.
    position = models.PositiveIntegerField(default=UNPLACED)
    # A chat a later read found that the owner has not looked at yet; cleared when
    # the owner saves the streak picker.
    is_new = models.BooleanField(default=False)
    # TikTok's permanent number for the contact. Unlike the @name, the name and the
    # picture it never changes, so a renamed contact is still the same chat. Empty
    # until a read finds it (inbox.services.clean_uid).
    tiktok_id = models.CharField(max_length=25, blank=True)
    # Set on a new chat that looks like an older chat under a new name (same
    # picture file or same last message). Only a suggestion: the owner confirms.
    rename_of = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="possible_renames",
    )
    # When a send reported this streak chat missing from TikTok's inbox. Cleared
    # when a read lists the chat again, a send to it works, it is removed, or the
    # owner dismisses the notice on the dashboard.
    not_found_at = models.DateTimeField(null=True, blank=True)
    # The name this contact had before a read found a new one. Kept as the ORIGINAL
    # name while the owner has not dismissed the notice; empty when only the
    # picture changed.
    renamed_from = models.CharField(max_length=200, blank=True)
    # When a read found a changed name or picture for this contact. Cleared when
    # the owner dismisses the notice on the dashboard.
    renamed_at = models.DateTimeField(null=True, blank=True)
    # How many non-empty reads in a row did not list this chat. Reset to 0 when a
    # read lists it. A hidden row (removed=True) with missed_reads > 0 is "gone
    # from TikTok" and comes back when a read lists it; removed=True with 0 means
    # the owner removed it (inbox.services.remove_chat) and it stays hidden.
    missed_reads = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-streak_days", "position", "-last_message_at", "-pk"]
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
