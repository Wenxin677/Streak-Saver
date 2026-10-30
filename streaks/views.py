from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from inbox import services as inbox_services
from streaks import services
from streaks.forms import ScheduleForm
from streaks.models import Schedule, Send


def _schedule(account):
    schedule, _ = Schedule.objects.get_or_create(
        account=account, defaults={"timezone": "UTC"}
    )
    return schedule


@login_required
def home(request):
    account = inbox_services.account_for(request.user)
    schedule = _schedule(account)
    today = services.local_now(schedule).date()
    chats = account.conversations.filter(streak_days__gt=0)
    done = set(
        Send.objects.filter(conversation__in=chats, day=today)
        .exclude(status=Send.Status.FAILED)
        .values_list("conversation_id", flat=True)
    )
    rows = [{"chat": chat, "sent_today": chat.pk in done} for chat in chats]
    return render(
        request,
        "streaks/home.html",
        {
            "account": account,
            "schedule": schedule,
            "rows": rows,
            "recent": Send.objects.filter(conversation__account=account).select_related(
                "conversation"
            )[:15],
        },
    )


@login_required
def schedule(request):
    account = inbox_services.account_for(request.user)
    instance = _schedule(account)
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
        {"form": form, "account": account, "now": timezone.now()},
    )
