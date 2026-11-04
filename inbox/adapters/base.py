"""What every TikTok connector shares: the chat shape and the error type.

A connector does two things: list the inbox and send one message. The real one
drives a browser (playwright.py); the fake one (fake.py) keeps chats in memory.
"""

from dataclasses import dataclass
from datetime import datetime


class TikTokError(Exception):
    """A check or a send failed; user_message is safe to show."""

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


# What a send puts in the chat.
STICKER = "sticker"
EMOJI = "emoji"


class Connector:
    def inbox(self):
        """Every chat in the inbox, as a list of Chat."""
        raise NotImplementedError

    def send(self, handle, kind, text):
        """Send exactly `kind` to the chat: STICKER (the first one in the sticker
        panel) or EMOJI (`text` typed as a message). Raise TikTokError if it
        can't; the caller decides about a fallback."""
        raise NotImplementedError

    def close(self):
        """Release the browser, if any."""

    def probe(self):
        """A dry run of a send that sends nothing: open the first chat and look
        for the message box and the sticker button. Never click the button,
        type or press Enter. Returns a list of (label, ok); a missing element
        is ok=False. Raise TikTokError if signed out."""
        raise NotImplementedError
