from django.conf import settings
from django.urls import reverse

from inbox import laptop_install
from inbox.services import owner_accounts, selected_account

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
        return {"nav_section": "", "nav_items": (), "nyro_accounts": []}
    app, name = match.app_name, match.url_name
    section = {"inbox": "inbox"}.get(app, "")
    if name == "home":
        section = "home"
    if name == "connection":
        section = "connection"
    items = tuple(
        {"section": s, "label": label, "url": reverse(url)} for s, label, url in NAV
    )
    account = selected_account(request)
    linked = bool(account and account.linked)
    accounts = owner_accounts(request)
    return {
        "nav_section": section,
        "nav_items": items,
        "account_linked": linked,
        "current_account": account,
        "tiktok_account_count": len(accounts),
        "nyro_accounts": [
            {"account": a.pk, "profile": a.profile, "label": a.label}
            for a in accounts
            if a.linked
        ],
        "helper_port": settings.LAPTOP_HELPER_PORT,
        "helper_version": laptop_install.helper_version(),
    }
