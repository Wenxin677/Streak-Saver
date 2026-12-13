from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from inbox import services as inbox_services
from inbox.models import Conversation
from streaks import services
from streaks.forms import SendSettingsForm
from streaks.models import Send

NOTICES = 5  # cards shown per kind; the rest are counted


def _server_notices(account):
    """What the dashboard says from stored state, so a reload keeps it: new chats
    the owner has not answered, contacts whose name or picture changed, and streak
    chats a send could not find (with up to 3 look-alikes each). Read-only."""
    if not account.linked:
        return [], [], []
    live = account.conversations.filter(removed=False)
    new = [
        c
        for c in live.filter(is_new=True, rename_of__isnull=True)
        if not inbox_services.not_a_chat(c.handle)
    ]
    changed = [
        c
        for c in live.filter(renamed_at__isnull=False).order_by("-renamed_at", "-pk")
        if not inbox_services.not_a_chat(c.handle)
    ]
    missing = list(
        live.filter(not_found_at__isnull=False, streak_days__gt=0).order_by(
            "-streak_days", "pk"
        )
    )
    matches = inbox_services.look_alikes_for(account, missing[:NOTICES])
    for chat in missing:
        chat.candidates = matches.get(chat.pk, [])
    return new, changed, missing


@login_required
def home(request):
    """The dashboard: the streak pet, today's count, the top streaks and Send now."""
    account = inbox_services.current_account(request)
    schedule = services.schedule_for(account)
    today = services.local_now(schedule).date()
    chats = list(account.conversations.filter(streak_days__gt=0, removed=False))
    done = set(
        Send.objects.filter(conversation__in=chats, day=today)
        .exclude(status=Send.Status.FAILED)
        .values_list("conversation_id", flat=True)
    )
    for chat in chats:
        if chat.pk in done:
            chat.today = "sent"
        else:
            chat.today = "paused" if chat.send_paused else "wait"
    states = [chat.today for chat in chats]
    total = len(chats)
    replied = states.count("sent")
    waiting = states.count("wait")
    mood, heat = services.pet_mood(replied, waiting)
    best = max([chat.streak_days for chat in chats] + [0])
    # Who to look at first: a reply is owed, then the longest streaks.
    needs = sorted(
        (chat for chat in chats if chat.today == "wait"),
        key=lambda c: (not c.awaiting_reply, -c.streak_days),
    )
    renames = inbox_services.rename_suggestions(account) if account.linked else []
    new_chats, changed_chats, not_found_chats = _server_notices(account)
    return render(
        request,
        "streaks/dashboard.html",
        {
            "account": account,
            "accounts": inbox_services.owner_accounts(request),
            "max_accounts": inbox_services.MAX_ACCOUNTS,
            **services.send_all_context(account),
            "today": today,
            "total": total,
            "replied": replied,
            "waiting": waiting,
            "waiting_chats": needs,
            "waiting_handles": [chat.handle for chat in needs],
            "pet_locked": waiting > 0,
            "renames": renames,
            "rename_more": max(len(renames) - 1, 0),
            "new_chats": new_chats[:NOTICES],
            "new_more": max(len(new_chats) - NOTICES, 0),
            "changed_chats": changed_chats[:NOTICES],
            "changed_more": max(len(changed_chats) - NOTICES, 0),
            "not_found_chats": not_found_chats[:NOTICES],
            "not_found_more": max(len(not_found_chats) - NOTICES, 0),
            "chat_count": account.conversations.count(),
            "next_up": needs[0] if needs else None,
            "paused_waiting": states.count("paused"),
            "pet_mood": mood,
            "pet_heat": f"{heat:.2f}",
            "pet_level": services.pet_level(best),
            "week": services.week_tracker(chats, today),
            "top_chats": sorted(chats, key=lambda c: -c.streak_days)[:3],
        },
    )


@login_required
@require_POST
def send_settings(request):
    account = inbox_services.current_account(request)
    form = SendSettingsForm(request.POST, instance=services.schedule_for(account))
    if form.is_valid():
        form.save()
        messages.success(request, "Send settings saved.")
    else:
        messages.error(request, "Pick an emoji.")
    return redirect(f"{reverse('inbox:connection')}#sending")


@login_required
@require_POST
def toggle_pause(request, pk):
    """Leave a chat out of the daily message, or put it back."""
    account = inbox_services.current_account(request)
    chat = get_object_or_404(Conversation, pk=pk, account=account)
    chat.send_paused = not chat.send_paused
    chat.save(update_fields=["send_paused"])
    verb = "paused" if chat.send_paused else "resumed"
    messages.success(request, f"{chat.name} {verb}.")
    return redirect("home")


@login_required
@require_GET
@never_cache
def send_list(request, pk):
    """What to send for one of the owner's accounts, so the page can send or read
    them one after the other without switching the session account. Read-only."""
    account = next(
        (a for a in inbox_services.owner_accounts(request) if a.pk == pk), None
    )
    if account is None:
        raise Http404
    context = services.send_all_context(account)
    return JsonResponse(
        {
            "account": account.pk,
            "profile": account.profile,
            "label": account.label,
            "linked": account.linked,
            "handles": context["send_handles"],
            "emoji": context["emoji_only"],
        }
    )
