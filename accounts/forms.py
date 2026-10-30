from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from accounts import throttle
from accounts.models import User


class LoginForm(AuthenticationForm):
    def clean(self):
        if throttle.is_locked(self.request, self.data.get("username")):
            raise ValidationError(throttle.LOCKED_MESSAGE, code="locked")
        return super().clean()


class SignupForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username",)
