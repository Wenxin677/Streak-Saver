from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Exists so the user model can be changed later."""
