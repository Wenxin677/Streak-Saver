from django.urls import path

from inbox import views

app_name = "inbox"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("tiktok/", views.connection, name="connection"),
    path("tiktok/test/", views.test_connection, name="test"),
    path("tiktok/test/status/", views.test_status, name="test_status"),
    path("tiktok/disconnect/", views.disconnect, name="disconnect"),
    path("laptop/setup/<str:system>/", views.laptop_setup, name="laptop_setup"),
    path("laptop/bundle.zip", views.laptop_bundle, name="laptop_bundle"),
    path("laptop/install.sh", views.laptop_install_sh, name="laptop_install_sh"),
    path("profile/", views.profile, name="profile"),
    path("edit/", views.edit_streaks, name="edit"),
    path("import/", views.import_chat_list, name="import"),
    path("sends/", views.record_laptop_sends, name="record_sends"),
    path("check/", views.inbox_check, name="check"),
    path("check/status/", views.inbox_check_status, name="check_status"),
]
