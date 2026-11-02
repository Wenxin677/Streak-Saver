from django.urls import path

from inbox import views

app_name = "inbox"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("tiktok/", views.connection, name="connection"),
    path("tiktok/test/", views.test_connection, name="test"),
    path("tiktok/test/status/", views.test_status, name="test_status"),
    path("tiktok/disconnect/", views.disconnect, name="disconnect"),
    path("profile/", views.profile, name="profile"),
    path("edit/", views.edit_streaks, name="edit"),
    path("check/", views.inbox_check, name="check"),
    path("check/status/", views.inbox_check_status, name="check_status"),
]
