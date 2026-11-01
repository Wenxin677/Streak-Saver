from django.db.models import Max
from django.urls import reverse

from inbox.models import Conversation, TikTokAccount

# (section, label, url name)
NAV = (
    ("home", "Dashboard", "home"),
    ("inbox", "Streaks", "inbox:inbox"),
    ("schedule", "Auto-reply", "streaks:schedule"),
    ("connection", "Settings", "inbox:connection"),
)


def _profile(user):
    """What the profile card shows. The TikTok handle is not stored."""
    account = TikTokAccount.objects.filter(owner=user).first()
    chats = account.conversations.all() if account else Conversation.objects.none()
    streaks = chats.filter(streak_days__gt=0)
    return {
        "connected": bool(account and account.is_connected),
        "checked_at": account.checked_at if account else None,
        "chat_count": chats.count(),
        "streak_count": streaks.count(),
        "best_streak": streaks.aggregate(best=Max("streak_days"))["best"] or 0,
    }


def nav_section(request):
    """Which main section the current page belongs to, and the nav to show."""
    match = getattr(request, "resolver_match", None)
    user = getattr(request, "user", None)
    if match is None or user is None or not user.is_authenticated:
        return {"nav_section": "", "nav_items": ()}
    app, name = match.app_name, match.url_name
    section = {"streaks": "schedule", "inbox": "inbox"}.get(app, "")
    if name == "home":
        section = "home"
    if name == "connection":
        section = "connection"
    items = tuple(
        {"section": s, "label": label, "url": reverse(url)} for s, label, url in NAV
    )
    return {
        "nav_section": section,
        "nav_items": items,
        "profile": _profile(user),
    }
