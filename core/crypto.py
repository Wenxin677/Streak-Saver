"""Encrypt secrets at rest (Fernet: AES + HMAC): the saved TikTok session."""

from django.conf import settings
from django.utils.translation import gettext


class KeyStorageError(Exception):
    def __init__(self, user_message):
        self.user_message = user_message
        super().__init__(user_message)


def is_configured():
    return bool(settings.FIELD_ENCRYPTION_KEY)


def _fernet():
    from cryptography.fernet import Fernet

    if not is_configured():
        raise KeyStorageError(
            gettext("Saving your TikTok session isn't set up on this site yet.")
        )
    try:
        return Fernet(settings.FIELD_ENCRYPTION_KEY)
    except ValueError as exc:  # malformed FIELD_ENCRYPTION_KEY
        raise KeyStorageError(
            gettext("Saving your TikTok session isn't set up correctly.")
        ) from exc


def encrypt(plaintext):
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token):
    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise KeyStorageError(
            gettext("The saved TikTok session is unreadable. Connect again.")
        ) from exc
