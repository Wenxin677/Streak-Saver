from django.urls import path

from streaks import views

app_name = "streaks"

urlpatterns = [
    path("send-settings/", views.send_settings, name="send_settings"),
    path("chats/<int:pk>/pause/", views.toggle_pause, name="toggle_pause"),
]
