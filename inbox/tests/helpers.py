from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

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
        account.session = "x"
        account.save()
    return account


def chat(handle, streak=0, name=None):
    return Chat(
        handle,
        name or handle.lstrip("@").title(),
        "hi",
        timezone.now() - timedelta(hours=1),
        False,
        f"{FLAME} {streak}" if streak else "",
    )


def keep_streaks(account, connector):
    """Read the inbox once and tick every chat that shows a streak, as the owner
    would on the Streaks page. The daily send only goes to ticked chats."""
    from inbox import services

    services.check(account, connector)
    account.conversations.filter(streak_days__gt=0).update(keep_alive=True)


def chat_row(name, at="", link="", badge=""):
    """HTML for one chat row of a TikTok-shaped inbox page (browser tests)."""
    return (
        '<div data-e2e="chat-list-item">'
        + (f'<a href="https://www.tiktok.com/@{link}">x</a>' if link else "")
        + f'<span data-e2e="chat-nickname">{name}</span>'
        + (f'<span data-e2e="chat-uniqueid">{at}</span>' if at else "")
        + '<p data-e2e="chat-lastmsg">hi</p>'
        + (f'<span class="badge">{badge}</span>' if badge else "")
        + "</div>"
    )
