from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from inbox import services
from inbox.adapters.base import Chat
from inbox.models import TikTokAccount

PASSWORD = "correct horse battery staple 42"
FLAME = "\U0001f525"


def make_user(name="ana"):
    return get_user_model().objects.create_user(name, password=PASSWORD)


def make_account(name="ana", connected=True):
    user = make_user(name)
    account = TikTokAccount.objects.create(owner=user)
    if connected:
        account.connected_at = timezone.now()
        account.save()
    return account


def seed(account, chats):
    """Store chats as the laptop import does (without going through the view)."""
    return services._store(account, chats)


def chat(handle, streak=0, name=None):
    return Chat(
        handle,
        name or handle.lstrip("@").title(),
        "hi",
        timezone.now() - timedelta(hours=1),
        False,
        f"{FLAME} {streak}" if streak else "",
    )
