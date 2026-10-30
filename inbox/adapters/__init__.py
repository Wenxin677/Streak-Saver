"""One connector per way of reaching TikTok. connector_for() picks it from
settings.TIKTOK_ADAPTER and decrypts the saved session."""

import json

from django.conf import settings

from core import crypto
from inbox.adapters.base import Chat, Connector, TikTokError
from inbox.adapters.fake import FakeConnector

__all__ = ["Chat", "Connector", "TikTokError", "connector_for"]


def connector_for(account):
    if settings.TIKTOK_ADAPTER == "fake":
        return FakeConnector()
    from inbox.adapters.browser import BrowserConnector

    if not account.is_connected:
        raise TikTokError("Connect your TikTok account first.")
    try:
        state = json.loads(crypto.decrypt(account.session))
    except crypto.KeyStorageError as exc:
        raise TikTokError(exc.user_message) from exc
    return BrowserConnector(state)
