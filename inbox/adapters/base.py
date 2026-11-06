"""What the laptop import and the daily send share: the chat shape, the error
type and the two kinds of message.
"""

from dataclasses import dataclass
from datetime import datetime


class TikTokError(Exception):
    """Something failed; user_message is safe to show."""

    def __init__(self, user_message):
        self.user_message = user_message
        super().__init__(user_message)


@dataclass(frozen=True)
class Chat:
    handle: str
    name: str
    preview: str = ""
    last_at: datetime | None = None
    unread: bool = False
    # Text of the streak badge beside the chat ("🔥 12"), or "" if it has none.
    streak_badge: str = ""
    # Link to the contact's profile picture, or "".
    avatar: str = ""
    # TikTok's permanent number for the contact, or "" when the read found none.
    uid: str = ""


# What a send puts in the chat.
STICKER = "sticker"
EMOJI = "emoji"
