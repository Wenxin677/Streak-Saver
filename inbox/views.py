from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from inbox import services
from inbox.adapters import TikTokError
from inbox.forms import SessionUploadForm


@login_required
def inbox(request):
    account = services.account_for(request.user)
    chats = account.conversations.all()
    if request.GET.get("streaks"):
        chats = chats.filter(streak_days__gt=0)
    return render(
        request,
        "inbox/inbox.html",
        {
            "account": account,
            "chats": chats,
            "only_streaks": bool(request.GET.get("streaks")),
        },
    )


@login_required
def connection(request):
    account = services.account_for(request.user)
    form = SessionUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.connect(account, form.cleaned_data["session"])
        except (ValueError, TikTokError) as exc:
            messages.error(request, getattr(exc, "user_message", None) or str(exc))
        else:
            messages.success(
                request, "TikTok connected. The next check reads your inbox."
            )
            return redirect("inbox:connection")
    return render(request, "inbox/connection.html", {"account": account, "form": form})


@require_POST
@login_required
def disconnect(request):
    services.disconnect(services.account_for(request.user))
    messages.success(request, "TikTok disconnected and the saved session deleted.")
    return redirect("inbox:connection")
