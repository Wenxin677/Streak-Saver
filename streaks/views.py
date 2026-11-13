from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from inbox import services as inbox_services
from inbox.models import Conversation
from streaks import services
from streaks.forms import SendSettingsForm
from streaks.models import Send

FACES_SHOWN = 8  # faces in the dashboard's Today card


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
    for chat in chats:
        chat.face = (
            "reply" if chat.today == "wait" and chat.awaiting_reply else chat.today
        )
    rank = {"reply": 0, "wait": 1, "paused": 2, "sent": 3}
    faces = sorted(chats, key=lambda c: (rank[c.face], -c.streak_days))
    return render(
        request,
        "streaks/dashboard.html",
        {
            "account": account,
            **services.send_all_context(account),
            "today": today,
            "total": total,
            "replied": replied,
            "waiting": waiting,
            "next_up": needs[0] if needs else None,
            "faces": faces[:FACES_SHOWN],
            "faces_more": max(total - FACES_SHOWN, 0),
            "paused_waiting": states.count("paused"),
            "pet_mood": mood,
            "pet_heat": f"{heat:.2f}",
            "best_streak": best,
            "pet_level": services.pet_level(best),
            "week": services.week_sends(chats, today),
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
