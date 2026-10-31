"""An in-memory TikTok, to try the app or test it without an account."""

from datetime import timedelta

from django.utils import timezone

from inbox.adapters.base import STICKER, Chat, Connector, TikTokError


class FakeConnector(Connector):
    def __init__(self, chats=None, fail_for=(), sticker_works=True):
        now = timezone.now()
        self.chats = (
            list(chats)
            if chats is not None
            else [
                Chat(
                    "@mia",
                    "Mia",
                    "see you tomorrow",
                    now - timedelta(hours=3),
                    True,
                    "\U0001f525 41",
                ),
                Chat(
                    "@leo",
                    "Leo",
                    "haha",
                    now - timedelta(hours=20),
                    False,
                    "\U0001f525 7",
                ),
                Chat("@sam", "Sam", "new video?", now - timedelta(days=3)),
            ]
        )
        self.fail_for = set(fail_for)
        self.sticker_works = sticker_works
        self.sent = []  # (handle, what was sent, text)

    def inbox(self):
        return list(self.chats)

    def send(self, handle, kind, text):
        if handle in self.fail_for:
            raise TikTokError("TikTok didn't let the message through.")
        if handle not in {chat.handle for chat in self.chats}:
            raise TikTokError("That chat isn't in your TikTok inbox any more.")
        if kind == STICKER and not self.sticker_works:
            raise TikTokError("The sticker panel didn't open.")
        self.sent.append((handle, kind, text))

    def probe(self):
        return [
            ("Opened a chat", True),
            ("Found the message box", True),
            ("Found the sticker button", True),
        ]
