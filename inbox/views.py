import json
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from inbox import laptop_install, services
from inbox.adapters.base import EMOJI
from inbox.models import Conversation
from streaks import services as streak_services
from streaks.forms import SendSettingsForm
from streaks.models import Send


@login_required
def inbox(request):
    """The Streaks page: chats with a streak, the chats without one, or all."""
    account = services.viewed_account(request)
    services.hide_non_chats(account)
    all_chats = account.conversations.filter(removed=False)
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
            "accounts": services.owner_accounts(request),
            "max_accounts": services.MAX_ACCOUNTS,
            "chats": shown,
            "tab": tab,
            "other": tab == "other",
            "streak_total": streak_chats.count(),
            "other_total": other_chats.count(),
            "all_total": all_chats.count(),
            "new_total": services.new_chat_count(account),
            "renames": services.rename_suggestions(account),
            "done": done,
            "scan": _scan_details(request) if tab == "all" else None,
            "helper_port": settings.LAPTOP_HELPER_PORT,
            **streak_services.send_all_context(account),
        },
    )


@login_required
def edit_streaks(request):
    """Saves the picker on the All chats tab (TikTok's web page does not show
    streaks, so the owner says which chats have one, how many days, which are
    groups and which are waiting for a reply). The old page address still works
    and goes to the tab, keeping the numbers the Connect page adds to the link."""
    tab = reverse("inbox:inbox") + "?tab=all"
    if request.method == "POST":
        account = _answer_account(request)
        try:
            services.set_streaks(account, request.POST)
        except ValueError as exc:
            if _in_background(request):
                del request.session  # as in _saved
                return JsonResponse({"error": str(exc)}, status=400)
            messages.error(request, str(exc))
        else:
            if _in_background(request):
                return _saved(request)
            messages.success(request, "Streaks saved.")
        return redirect(tab)
    query = request.GET.urlencode()
    return redirect(tab + ("&" + query if query else ""))


def _scan_details(request):
    """How the last read went, from the numbers the Connect page adds to the
    link. Whole numbers and one of three words only; anything else is ignored."""
    out = {}
    for key in ("rows", "chats", "same_name", "skipped", "rounds", "ids"):
        raw = request.GET.get(key, "")
        if raw.isascii() and raw.isdigit() and len(raw) <= 5:
            out[key] = int(raw)
    stop = request.GET.get("stop")
    if stop in ("end", "limit", "rounds"):
        out["stop"] = stop
    return out if "chats" in out else None


MAX_IMPORT_BYTES = 2_000_000


@require_POST
@login_required
def import_chat_list(request):
    """The Connect button posts the chat list the laptop read; the owner then
    picks the streaks on the next page."""
    length = request.headers.get("content-length", "0")
    if not length.isascii() or not length.isdigit() or int(length) > MAX_IMPORT_BYTES:
        return JsonResponse({"error": "The chat list is too large."}, status=413)
    try:
        data = json.loads(request.body or b"null")
    except ValueError, RecursionError:  # RecursionError: nested too deeply
        return JsonResponse({"error": "Bad request."}, status=400)
    partial = data.get("partial", False) if isinstance(data, dict) else False
    if not isinstance(partial, bool):
        return JsonResponse({"error": "partial must be true or false."}, status=400)
    account = services.account_named_in(request, data)
    chats = data.get("chats") if isinstance(data, dict) else None
    changed = []
    compare_at = data.get("compare_at") if isinstance(data, dict) else None
    quick_check = None
    if (
        isinstance(compare_at, int)
        and not isinstance(compare_at, bool)
        and 0 <= compare_at <= services.MAX_IMPORT
        and not partial
    ):
        quick_check = {"from": compare_at}  # anything else is ignored, never a 400
    try:
        count = services.import_chats(
            account, chats, changed, partial=partial, quick_check=quick_check
        )
    except UnicodeError:  # a ValueError whose text is not meant for the page
        return JsonResponse({"error": "Bad request."}, status=400)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    services.sync_label(account, data.get("me"), chats)
    reply = {
        "count": count,
        "new": services.new_chat_count(account),
        "next": reverse("inbox:edit"),
        "renames": len(services.rename_suggestions(account)),
        "changed": changed,
    }
    if quick_check is not None:
        reply["quick_miss"] = quick_check["missed"]
    return JsonResponse(reply)


@require_POST
@login_required
def remove_chat(request, pk):
    """Take a chat that has no streak off the list. The page calls this once its
    5 second undo timer has run out."""
    account = services.current_account(request)
    try:
        found = services.remove_chat(account, pk)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    if not found:
        raise Http404
    return JsonResponse({"removed": pk})


def _back_to_list(request):
    tab = request.POST.get("tab")
    if request.POST.get("back") == "home":
        return redirect("home")
    url = reverse("inbox:inbox")
    return redirect(f"{url}?tab={tab}" if tab in ("all", "other") else url)


def _in_background(request):
    """The page saves in the background (assets/js/answers.js and busy.js) and
    wants no page back."""
    return request.headers.get("X-Background") == "1"


def _answer_account(request):
    """The account an answer is for. A background answer names the account its
    card was drawn for, so a switch right after the click cannot move it."""
    if not _in_background(request):
        return services.current_account(request)
    raw = request.POST.get("account", "")
    ok = raw.isascii() and raw.isdigit() and len(raw) <= 18
    return services.account_named_in(request, {"account": int(raw)} if ok else {})


def _saved(request):
    """The empty "saved" answer. The session is deliberately not written back: this
    request may end after the owner has switched account, and saving the copy it
    read at the start would undo that switch."""
    del request.session
    return HttpResponse(status=204)


@require_POST
@login_required
def mark_streak(request, pk):
    """The Streak / Not a streak button on a chat in the list."""
    account = _answer_account(request)
    chat = services.mark_streak(account, pk, request.POST.get("streak") == "1")
    if chat is None:
        raise Http404
    if _in_background(request):
        return _saved(request)
    return _back_to_list(request)


def _stale_suggestion(request):
    """The suggestion is gone (already merged, dismissed or refreshed by a newer
    read, e.g. a stale page or a double click): go back to the list, not a 404.
    A background answer gets 409, so the page can say so."""
    if _in_background(request):
        del request.session  # as in _saved: do not undo an account switch
        return HttpResponse(status=409)
    messages.info(
        request, "That suggestion is no longer there. The list is up to date."
    )
    return _back_to_list(request)


@require_POST
@login_required
def confirm_rename(request, pk):
    """The Merge button on "is this chat the same one renamed?"."""
    chat = services.confirm_rename(_answer_account(request), pk)
    if chat is None:
        return _stale_suggestion(request)
    if _in_background(request):
        return _saved(request)
    messages.success(request, f"{chat.name}: kept the streak and history.")
    return _back_to_list(request)


@require_POST
@login_required
def dismiss_rename(request, pk):
    """The Not the same button: it is a different chat."""
    if not services.dismiss_rename(_answer_account(request), pk):
        return _stale_suggestion(request)
    if _in_background(request):
        return _saved(request)
    return _back_to_list(request)


@require_POST
@login_required
def dismiss_change(request, pk):
    """The Dismiss button on "name or picture changed"."""
    if not services.dismiss_change(services.current_account(request), pk):
        raise Http404
    return _back_to_list(request)


@require_POST
@login_required
def dismiss_not_found(request, pk):
    """The Dismiss button on "Chat not found"."""
    if not services.dismiss_not_found(_answer_account(request), pk):
        if _in_background(request):
            return _stale_suggestion(request)
        raise Http404
    if _in_background(request):
        return _saved(request)
    return _back_to_list(request)


# A NUL or half a surrogate pair: JSON allows both, the database cannot take them.
UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _string_list(value):
    ok = isinstance(value, list) and len(value) <= services.MAX_IMPORT
    ok = ok and all(isinstance(v, str) and not UNSTORABLE.search(v) for v in value)
    return value if ok else None


RUN_ID = re.compile(r"[A-Za-z0-9-]{0,64}")
RUN_ID_SECONDS = 3600  # far longer than the page goes on trying


@require_POST
@login_required
@transaction.atomic
def record_laptop_sends(request):
    """The page reports what the laptop sent, so the Streaks page can say so."""
    length = request.headers.get("content-length", "0")
    if not length.isascii() or not length.isdigit() or int(length) > MAX_IMPORT_BYTES:
        return JsonResponse({"error": "Too large."}, status=413)
    try:
        data = json.loads(request.body or b"null")
    except ValueError, RecursionError:
        data = None
    account = services.account_named_in(request, data)
    lists = (
        [_string_list(data.get(k, [])) for k in ("sent", "emoji", "failed", "missing")]
        if (isinstance(data, dict))
        else [None]
    )
    run = data.get("run", "") if isinstance(data, dict) else ""
    if None in lists or not (isinstance(run, str) and RUN_ID.fullmatch(run)):
        return JsonResponse({"error": "Bad request."}, status=400)
    schedule = streak_services.schedule_for(account)
    day = streak_services.local_now(schedule).date()
    # The page posts a log again when it got no answer, which may be after the log
    # was saved. The claim is a row of the database cache, so it commits or rolls
    # back together with the sends. A page from before the id sends none.
    key = f"sendlog:{account.pk}:{run}"
    if run and not cache.add(key, 0, RUN_ID_SECONDS):
        made = cache.get(key, 0)
    else:
        made = streak_services.record_laptop_sends(account, day, *lists[:3])
        if run:
            cache.set(key, made, RUN_ID_SECONDS)
    # The names of the chats that were not sent, for the page to show. Only this
    # account's own chats; the page has no names for chats it does not list.
    named = dict(
        Conversation.objects.filter(account=account, handle__in=lists[2]).values_list(
            "handle", "name"
        )
    )
    failed_names = [named[h] for h in dict.fromkeys(lists[2]) if h in named]
    missing = [
        {
            "pk": chat.pk,
            "name": chat.name,
            "candidates": [{"pk": c.pk, "name": c.name} for c in candidates],
        }
        for chat, candidates in services.not_found_candidates(account, lists[3])
    ]
    return JsonResponse(
        {"count": made, "failed_names": failed_names, "missing": missing}
    )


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
def connection(request):
    account = services.current_account(request)
    schedule = streak_services.schedule_for(account)
    today = streak_services.local_now(schedule).date()
    todo = streak_services.pending(account, today)
    return render(
        request,
        "inbox/connection.html",
        {
            "account": account,
            "accounts": list(request.user.tiktok_accounts.all()),
            "max_accounts": services.MAX_ACCOUNTS,
            "send_handles": [chat.handle for chat in todo],
            "settings_form": SendSettingsForm(instance=schedule),
            "emoji_only": schedule.kind == EMOJI,
            "helper_port": settings.LAPTOP_HELPER_PORT,
            "helper_command": _helper_command(request),
            "helper_site": _site(request),
            "helper_version": laptop_install.helper_version(),
        },
    )


def _back_to_accounts():
    return redirect(f"{reverse('inbox:connection')}#accounts")


@require_POST
@login_required
def account_add(request):
    """Link another TikTok account and make it the active one, so the next
    Connect signs into it in its own laptop browser folder."""
    try:
        account = services.add_account(request.user, request.POST.get("label"))
    except ValueError as exc:
        messages.error(request, str(exc))
    else:
        services.select_account(request, account.pk)
        messages.success(
            request,
            f"{account.label} added and selected. Press Connect to sign in to it.",
        )
    return _back_to_accounts()


@require_POST
@login_required
def account_switch(request, pk):
    account = services.select_account(request, pk)
    if account is None:
        raise Http404
    htmx = request.headers.get("HX-Request")
    if htmx and request.POST.get("inline") == "1":
        # The Streaks page switches tabs in place: tell the page which account is
        # now active and let it redraw; no reload and no flash message.
        response = HttpResponse(status=200)
        response["HX-Trigger"] = json.dumps(
            {
                "nyro:account": {
                    "account": account.pk,
                    "profile": account.profile,
                    "linked": account.linked,
                    "label": account.label,
                }
            }
        )
        return response
    messages.success(request, f"Now using {account.label}.")
    if htmx:
        # The profile card switches by htmx; a full reload makes every page
        # script pick up the new account. The answer carries the new account's
        # card so the reloaded page can show it without another request.
        response = _render_profile(request)
        response["HX-Refresh"] = "true"
        return response
    return _back_to_accounts()


@require_POST
@login_required
def account_remove(request, pk):
    try:
        account = services.remove_account(request, pk)
    except ValueError as exc:
        messages.error(request, str(exc))
        return _back_to_accounts()
    if account is None:
        raise Http404
    messages.success(request, f"{account.label} removed.")
    return _back_to_accounts()


@login_required
@require_GET
def profile(request):
    """The numbers in the profile card. Loaded when the card opens, so ordinary
    page loads do not pay for these queries."""
    return _render_profile(request)


@require_GET
@login_required
@never_cache
def read_plan(request):
    """The chats the laptop already knows, so a quick read can stop early. The
    page names its account; one that is not the owner's falls back to the active
    one."""
    raw = request.GET.get("account", "")
    ok = raw.isascii() and raw.isdigit() and len(raw) <= 18
    data = {"account": int(raw)} if ok else {}
    account = services.account_named_in(request, data)
    return JsonResponse({"plan": services.quick_read_plan(account)})


def _render_profile(request):
    account = services.current_account(request)
    streaks = account.conversations.filter(streak_days__gt=0, removed=False)
    return render(
        request,
        "inbox/_profile.html",
        {
            "account": account,
            "chat_count": account.conversations.filter(removed=False).count(),
            "streak_count": streaks.count(),
            "accounts": services.owner_accounts(request),
            "max_accounts": services.MAX_ACCOUNTS,
            **streak_services.send_all_context(account),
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
@never_cache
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
@never_cache
def laptop_bundle(request):
    """The helper's code. Public on purpose: the installer fetches it with no login."""
    return _download(
        request,
        laptop_install.bundle_zip(),
        "application/zip",
        "streak-saver-laptop.zip",
    )


@require_GET
@never_cache
def laptop_install_sh(request):
    """The Mac script as text, for `curl ... | bash`. Public, like the zip."""
    try:
        body = laptop_install.mac_script(_site(request), settings.LAPTOP_HELPER_PORT)
    except ValueError:
        return HttpResponseBadRequest(
            "This site's address cannot be put in an installer."
        )
    return HttpResponse(body, content_type="text/plain; charset=utf-8")
