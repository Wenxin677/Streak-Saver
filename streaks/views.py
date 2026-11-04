from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from inbox import services as inbox_services
from inbox.adapters.base import EMOJI
from inbox.models import Conversation
from streaks import runs, services
from streaks.forms import SendSettingsForm
from streaks.models import Send


def _panel(account, schedule):
    """Context for the Send now card: the latest run and its result rows."""
    run = runs.latest(account)
    rows = runs.report(run, schedule, not run.is_running) if run else []
    return {"account": account, "run": run, "run_rows": rows}


def _is_htmx(request):
    return request.headers.get("HX-Request") == "true"


@login_required
def home(request):
    """The dashboard: the top figures, the top streaks and Send now."""
    account = inbox_services.account_for(request.user)
    schedule = services.schedule_for(account)
    today = services.local_now(schedule).date()
    chats = list(account.conversations.filter(streak_days__gt=0))
    done = set(
        Send.objects.filter(conversation__in=chats, day=today)
        .exclude(status=Send.Status.FAILED)
        .values_list("conversation_id", flat=True)
    )
    paused = sum(1 for chat in chats if chat.send_paused)
    replied = sum(1 for chat in chats if chat.pk in done)
    total = len(chats)
    waiting = (
        total
        - replied
        - sum(1 for chat in chats if chat.send_paused and chat.pk not in done)
    )
    return render(
        request,
        "streaks/dashboard.html",
        {
            **_panel(account, schedule),
            "emoji_only": schedule.kind == EMOJI,
            "total": total,
            "replied": replied,
            "waiting": waiting,
            "paused": paused,
            "reply_pct": round(100 * replied / total) if total else 0,
            "other_chats": account.conversations.filter(streak_days=0).count(),
            "best_streak": max([chat.streak_days for chat in chats] + [0]),
            "top_chats": sorted(chats, key=lambda c: -c.streak_days)[:4],
        },
    )


def _panel_response(request, account):
    schedule = services.schedule_for(account)
    return render(request, "streaks/_send_panel.html", _panel(account, schedule))


@login_required
@require_POST
def send_now(request):
    account = inbox_services.account_for(request.user)
    if account.is_connected:
        runs.start(account)  # a run already going is shown, not doubled
    if _is_htmx(request):
        return _panel_response(request, account)  # says if TikTok isn't connected
    if not account.is_connected:
        messages.error(request, "Connect TikTok first.")
    return redirect("home")


@login_required
@require_GET
def send_status(request):
    account = inbox_services.account_for(request.user)
    response = _panel_response(request, account)
    run = runs.latest(account)
    if run is not None and not run.is_running:
        # The run just ended: reload once so the lists below show it too.
        response["HX-Refresh"] = "true"
    return response


@login_required
@require_POST
def send_settings(request):
    account = inbox_services.account_for(request.user)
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
    account = inbox_services.account_for(request.user)
    chat = get_object_or_404(Conversation, pk=pk, account=account)
    chat.send_paused = not chat.send_paused
    chat.save(update_fields=["send_paused"])
    verb = "paused" if chat.send_paused else "resumed"
    messages.success(request, f"{chat.name} {verb}.")
    return redirect("home")
