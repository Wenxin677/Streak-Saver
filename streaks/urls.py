from django.urls import path

from streaks import cron, views

app_name = "streaks"

urlpatterns = [
    path("cron/run/", cron.cron_run, name="cron_run"),
    path("schedule/", views.schedule, name="schedule"),
    path("send-now/", views.send_now, name="send_now"),
    path("send-now/status/", views.send_status, name="send_status"),
    path("send-settings/", views.send_settings, name="send_settings"),
    path("chats/<int:pk>/pause/", views.toggle_pause, name="toggle_pause"),
    path("chats/<int:pk>/keep/", views.toggle_keep, name="toggle_keep"),
]
