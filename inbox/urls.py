from django.urls import path

from inbox import views

app_name = "inbox"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("tiktok/", views.connection, name="connection"),
    path("tiktok/disconnect/", views.disconnect, name="disconnect"),
]
