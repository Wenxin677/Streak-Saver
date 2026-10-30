from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.http import Http404
from django.shortcuts import redirect, render

from accounts import throttle
from accounts.forms import LoginForm, SignupForm


class LoginView(auth_views.LoginView):
    authentication_form = LoginForm

    def get_context_data(self, **kwargs):
        return super().get_context_data(signup_open=signup_open(), **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        throttle.remember_device(response, form.get_user().get_username())
        return response


def signup_open():
    """The first account can always sign up; later ones only if SIGNUP_OPEN."""
    return settings.SIGNUP_OPEN or not get_user_model().objects.exists()


def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    if not signup_open():
        raise Http404("Sign-up is closed.")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("home")
    return render(request, "accounts/signup.html", {"form": form})
