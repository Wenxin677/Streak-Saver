import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Max
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST

from inbox import checks, laptop_install, services
from inbox.adapters import TikTokError
from inbox.adapters.base import EMOJI
from inbox.forms import PasteForm, SessionUploadForm
from streaks import services as streak_services
from streaks.forms import SendSettingsForm
from streaks.models import Send


def _is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def _check_panel(account):
    """Context for the Inbox page's "Check inbox now" panel."""
    running = checks.is_running(account)
    return {
        "account": account,
        "running": running,
        "busy_note": "" if running else checks.busy_note(account),
    }


def _card(account):
    """Context for the account card (also the polled partial)."""
    running = checks.is_running(account)
    return {
        "account": account,
        "running": running,
        "result": None if running else checks.result(account),
        "busy_note": "" if running else checks.busy_note(account),
        "probe": None if running else checks.probe_result(account),
        "hint": services.session_hint(account),
    }


@login_required
def inbox(request):
    """The Streaks page: chats with a streak, the chats without one, or all."""
    account = services.account_for(request.user)
    all_chats = account.conversations.all()
    tab = request.GET.get("tab")
    tab = tab if tab in ("all", "other") else "streaks"
    streak_chats = all_chats.filter(streak_days__gt=0)
    other_chats = all_chats.filter(streak_days=0)
    shown = {"all": all_chats, "other": other_chats, "streaks": streak_chats}[tab]
    schedule = streak_services.schedule_for(account)
    today = streak_services.local_now(schedule).date()
    done = set(
        Send.objects.filter(conversation__in=shown, day=today)
        .exclude(status=Send.Status.FAILED)
        .values_list("conversation_id", flat=True)
    )
    return render(
        request,
        "inbox/inbox.html",
        {
            "account": account,
            "chats": shown,
            "tab": tab,
            "other": tab == "other",
            "streak_total": streak_chats.count(),
            "other_total": other_chats.count(),
            "all_total": all_chats.count(),
            "done": done,
            "helper_port": settings.LAPTOP_HELPER_PORT,
            **streak_services.send_all_context(account),
            **_check_panel(account),
        },
    )


@login_required
def edit_streaks(request):
    """Every chat from the last check, so the owner can say which have a streak
    (TikTok's web page does not show it), how many days, which are groups and
    which are waiting for a reply."""
    account = services.account_for(request.user)
    if request.method == "POST":
        try:
            services.set_streaks(account, request.POST)
        except ValueError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Streaks saved.")
            return redirect("inbox:inbox")
        return redirect("inbox:edit")
    chats = sorted(account.conversations.all(), key=lambda c: c.name.casefold())
    return render(request, "inbox/edit.html", {"account": account, "chats": chats})


MAX_IMPORT_BYTES = 400_000


@require_POST
@login_required
def import_chat_list(request):
    """The Connect button posts the chat list the laptop read; the owner then
    picks the streaks on the next page."""
    account = services.account_for(request.user)
    length = request.headers.get("content-length", "0")
    if not length.isascii() or not length.isdigit() or int(length) > MAX_IMPORT_BYTES:
        return JsonResponse({"error": "The chat list is too large."}, status=413)
    try:
        data = json.loads(request.body or b"null")
    except ValueError:
        return JsonResponse({"error": "Bad request."}, status=400)
    try:
        count = services.import_chats(
            account, data.get("chats") if isinstance(data, dict) else None
        )
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    return JsonResponse({"count": count, "next": reverse("inbox:edit")})


def _string_list(value):
    ok = isinstance(value, list) and len(value) <= services.MAX_IMPORT
    return value if ok and all(isinstance(v, str) for v in value) else None


@require_POST
@login_required
def record_laptop_sends(request):
    """The page reports what the laptop sent, so the Streaks page can say so."""
    account = services.account_for(request.user)
    length = request.headers.get("content-length", "0")
    if not length.isascii() or not length.isdigit() or int(length) > MAX_IMPORT_BYTES:
        return JsonResponse({"error": "Too large."}, status=413)
    try:
        data = json.loads(request.body or b"null")
    except ValueError:
        data = None
    lists = (
        [_string_list(data.get(k, [])) for k in ("sent", "emoji", "failed")]
        if (isinstance(data, dict))
        else [None]
    )
    if None in lists:
        return JsonResponse({"error": "Bad request."}, status=400)
    schedule = streak_services.schedule_for(account)
    day = streak_services.local_now(schedule).date()
    made = streak_services.record_laptop_sends(account, day, *lists)
    return JsonResponse({"count": made})


def _helper_command(request):
    """The one command that starts laptop/helper.py for this site."""
    command = (
        "uv run --group laptop python laptop/helper.py "
        f"--site {request.scheme}://{request.get_host()}"
    )
    if settings.LAPTOP_HELPER_PORT != 18765:
        command += f" --port {settings.LAPTOP_HELPER_PORT}"
    return command


@login_required
@sensitive_post_parameters("cookie", "session")
def connection(request):
    account = services.account_for(request.user)
    schedule = streak_services.schedule_for(account)
    today = streak_services.local_now(schedule).date()
    todo = streak_services.pending(account, today, fresh=False)
    paste = PasteForm()
    upload = SessionUploadForm()
    if request.method == "POST":
        if "cookie" in request.POST:
            paste = PasteForm(request.POST)
            ok = paste.is_valid()
            raw = paste.cleaned_data.get("cookie") if ok else None
        else:
            upload = SessionUploadForm(request.POST, request.FILES)
            ok = upload.is_valid()
            raw = upload.cleaned_data.get("session") if ok else None
        if ok:
            try:
                services.connect(account, raw)
            except (ValueError, TikTokError) as exc:
                messages.error(request, getattr(exc, "user_message", None) or str(exc))
            else:
                messages.success(
                    request, "TikTok connected. Press Test connection to check it."
                )
                return redirect("inbox:connection")
    return render(
        request,
        "inbox/connection.html",
        {
            **_card(account),
            "paste": paste,
            "upload": upload,
            "send_handles": [chat.handle for chat in todo],
            "settings_form": SendSettingsForm(instance=schedule),
            "emoji_only": schedule.kind == EMOJI,
            "helper_port": settings.LAPTOP_HELPER_PORT,
            "helper_command": _helper_command(request),
            "helper_site": _site(request),
        },
    )


@require_POST
@login_required
def disconnect(request):
    services.disconnect(services.account_for(request.user))
    messages.success(request, "TikTok disconnected and the saved session deleted.")
    return redirect("inbox:connection")


@require_POST
@login_required
def test_connection(request):
    account = services.account_for(request.user)
    if not account.is_connected:
        messages.error(request, "Connect TikTok first.")
        return redirect("inbox:connection")
    checks.start(account, probe=True)  # one already going is just shown
    if _is_htmx(request):
        return render(request, "inbox/_account_card.html", _card(account))
    return redirect("inbox:connection")


@require_GET
@login_required
def test_status(request):
    account = services.account_for(request.user)
    return render(request, "inbox/_account_card.html", _card(account))


@require_POST
@login_required
def inbox_check(request):
    account = services.account_for(request.user)
    if not account.is_connected:
        messages.error(request, "Connect TikTok first.")
        return redirect("inbox:connection")
    checks.start(account)  # one already going is just shown
    if _is_htmx(request):
        return render(request, "inbox/_check_panel.html", _check_panel(account))
    return redirect("inbox:inbox")


@require_GET
@login_required
def inbox_check_status(request):
    account = services.account_for(request.user)
    context = _check_panel(account)
    response = render(request, "inbox/_check_panel.html", context)
    if not context["running"]:
        response["HX-Refresh"] = "true"  # reload the list once, then stop polling
    return response


@login_required
@require_GET
def profile(request):
    """The numbers in the profile card. Loaded when the card opens, so ordinary
    page loads do not pay for these queries."""
    account = services.account_for(request.user)
    streaks = account.conversations.filter(streak_days__gt=0)
    return render(
        request,
        "inbox/_profile.html",
        {
            "account": account,
            "chat_count": account.conversations.count(),
            "streak_count": streaks.count(),
            "best_streak": streaks.aggregate(best=Max("streak_days"))["best"] or 0,
        },
    )


def _site(request):
    return f"{request.scheme}://{request.get_host()}"


def _download(request, body, content_type, filename):
    response = HttpResponse(body, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@require_GET
@login_required
def laptop_setup(request, system):
    """The one-click installer for this laptop's system (Mac zip or Windows .bat)."""
    if system not in ("mac", "windows"):
        raise Http404
    port = settings.LAPTOP_HELPER_PORT
    try:
        if system == "mac":
            body = laptop_install.mac_zip(_site(request), port)
            return _download(request, body, "application/zip", "Streak Saver Setup.zip")
        body = laptop_install.windows_script(_site(request), port)
    except ValueError:
        return HttpResponseBadRequest(
            "This site's address cannot be put in an installer."
        )
    return _download(
        request, body, "application/octet-stream", laptop_install.WINDOWS_NAME
    )


@require_GET
def laptop_bundle(request):
    """The helper's code. Public on purpose: the installer fetches it with no login."""
    return _download(
        request,
        laptop_install.bundle_zip(),
        "application/zip",
        "streak-saver-laptop.zip",
    )


@require_GET
def laptop_install_sh(request):
    """The Mac script as text, for `curl ... | bash`. Public, like the zip."""
    try:
        body = laptop_install.mac_script(_site(request), settings.LAPTOP_HELPER_PORT)
    except ValueError:
        return HttpResponseBadRequest(
            "This site's address cannot be put in an installer."
        )
    return HttpResponse(body, content_type="text/plain; charset=utf-8")
