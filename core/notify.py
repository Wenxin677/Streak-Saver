"""Send a Telegram message to the owner. Off unless both settings are set.

The URL contains the bot token, so nothing here logs the URL, the token or
the response body.
"""

import logging
import urllib.parse
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

TIMEOUT = 10  # seconds


def is_configured():
    return bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID)


def send(text):
    """Post `text` to the owner's chat. True on success, False otherwise."""
    if not is_configured():
        return False
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    data = urllib.parse.urlencode(
        {
            "chat_id": settings.TELEGRAM_CHAT_ID,
            "text": text,
            "disable_web_page_preview": "true",
        }
    ).encode()
    try:
        request = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(request, timeout=TIMEOUT):  # noqa: S310 (fixed https URL)
            pass
    except Exception as exc:
        logger.warning("Telegram alert failed: %s", type(exc).__name__)
        return False
    return True
