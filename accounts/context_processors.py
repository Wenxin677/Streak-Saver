from django.conf import settings
from django.db.models import Q
from django.urls import reverse

from inbox.models import TikTokAccount

# (section, label, url name)
NAV = (
    ("home", "Dashboard", "home"),
    ("inbox", "Streaks", "inbox:inbox"),
    ("connection", "Settings", "inbox:connection"),
)


def nav_section(request):
    """Which main section the current page belongs to, and the nav to show."""
    match = getattr(request, "resolver_match", None)
    user = getattr(request, "user", None)
    if match is None or user is None or not user.is_authenticated:
        return {"nav_section": "", "nav_items": ()}
    app, name = match.app_name, match.url_name
    section = {"inbox": "inbox"}.get(app, "")
    if name == "home":
        section = "home"
    if name == "connection":
        section = "connection"
    items = tuple(
        {"section": s, "label": label, "url": reverse(url)} for s, label, url in NAV
    )
    linked = TikTokAccount.objects.filter(
        Q(connected_at__isnull=False) | ~Q(session=""), owner=user
    ).exists()
    return {
        "nav_section": section,
        "nav_items": items,
        "account_linked": linked,
        "helper_port": settings.LAPTOP_HELPER_PORT,
    }
