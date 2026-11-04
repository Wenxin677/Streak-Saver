"""What the inbox app shares about TikTok: the chat shape and the error type.
Only selectors.py knows how TikTok's page is built; the laptop helper ships it.
"""

from inbox.adapters.base import Chat, TikTokError

__all__ = ["Chat", "TikTokError"]
