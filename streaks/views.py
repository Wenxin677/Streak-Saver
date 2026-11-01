from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from inbox import services as inbox_services
from inbox.models import Conversation
from streaks import runs, services
from streaks.forms import ScheduleForm, SendSettingsForm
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
    """The dashboard: how many streaks, how many are answered today, a week of sends."""
    account = inbox_services.account_for(request.user)
    schedule = services.schedule_for(account)
    today = services.local_now(schedule).date()
    chats = account.conversations.filter(keep_alive=True)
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
    week = [today - timedelta(days=n) for n in range(6, -1, -1)]
    per_day = dict(
        Send.objects.filter(conversation__account=account, day__in=week)
        .exclude(status=Send.Status.FAILED)
        .values("day")
        .annotate(n=Count("id"))
        .values_list("day", "n")
    )
    bars = [{"day": d, "n": per_day.get(d, 0)} for d in week]
    top = max([bar["n"] for bar in bars] + [1])
    for bar in bars:
        bar["pct"] = round(100 * bar["n"] / top)
    return render(
        request,
        "streaks/dashboard.html",
        {
            **_panel(account, schedule),
            "schedule": schedule,
            "schedule_enabled": settings.SCHEDULE_ENABLED,
            "settings_form": SendSettingsForm(instance=schedule),
            "total": total,
            "replied": replied,
            "waiting": waiting,
            "paused": paused,
            "reply_pct": round(100 * replied / total) if total else 0,
            "other_chats": account.conversations.filter(keep_alive=False).count(),
            "best_streak": max([chat.streak_days for chat in chats] + [0]),
            "bars": bars,
            "top_chats": sorted(chats, key=lambda c: -c.streak_days)[:4],
            "recent": Send.objects.filter(conversation__account=account).select_related(
                "conversation"
            )[:6],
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
    return redirect("home")


@login_required
def schedule(request):
    account = inbox_services.account_for(request.user)
    instance = services.schedule_for(account)
    if request.method == "POST" and not settings.SCHEDULE_ENABLED:
        messages.error(request, "Automatic sending isn't available yet.")
        return redirect("streaks:schedule")
    form = ScheduleForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        changed = form.save(commit=False)
        # A new time or a switch back on means "today is not done yet".
        changed.last_done_day = None
        changed.save()
        messages.success(request, "Auto-reply saved.")
        return redirect("streaks:schedule")
    return render(
        request,
        "streaks/schedule.html",
        {
            "form": form,
            "account": account,
            "now": timezone.now(),
            "schedule_enabled": settings.SCHEDULE_ENABLED,
        },
    )


@login_required
@require_POST
def toggle_keep(request, pk):
    """Tick a chat to get the daily message, or untick it."""
    account = inbox_services.account_for(request.user)
    chat = get_object_or_404(Conversation, pk=pk, account=account)
    chat.keep_alive = not chat.keep_alive
    chat.save(update_fields=["keep_alive"])
    verb = "is kept alive" if chat.keep_alive else "is no longer kept alive"
    messages.success(request, f"{chat.name} {verb}.")
    return redirect("inbox:inbox")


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
