from django.urls import reverse

# (section, label, url name)
NAV = (
    ("home", "Dashboard", "home"),
    ("inbox", "Streaks", "inbox:inbox"),
    ("schedule", "Auto-reply", "streaks:schedule"),
    ("connection", "Settings", "inbox:connection"),
)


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
    return {"nav_section": section, "nav_items": items}
