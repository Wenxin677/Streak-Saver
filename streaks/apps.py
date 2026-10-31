from django.apps import AppConfig


class StreaksConfig(AppConfig):
    name = "streaks"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from streaks import alerts  # noqa: F401  (connects the signal receivers)
