from django.urls import path

from inbox import views

app_name = "inbox"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("tiktok/", views.connection, name="connection"),
    path("accounts/add/", views.account_add, name="account_add"),
    path("accounts/<int:pk>/switch/", views.account_switch, name="account_switch"),
    path("accounts/<int:pk>/remove/", views.account_remove, name="account_remove"),
    path("laptop/setup/<str:system>/", views.laptop_setup, name="laptop_setup"),
    path("laptop/bundle.zip", views.laptop_bundle, name="laptop_bundle"),
    path("laptop/install.sh", views.laptop_install_sh, name="laptop_install_sh"),
    path("profile/", views.profile, name="profile"),
    path("edit/", views.edit_streaks, name="edit"),
    path("remove/<int:pk>/", views.remove_chat, name="remove_chat"),
    path("streak/<int:pk>/", views.mark_streak, name="mark_streak"),
    path("rename/<int:pk>/merge/", views.confirm_rename, name="confirm_rename"),
    path("rename/<int:pk>/dismiss/", views.dismiss_rename, name="dismiss_rename"),
    path("change/<int:pk>/dismiss/", views.dismiss_change, name="dismiss_change"),
    path(
        "notfound/<int:pk>/dismiss/", views.dismiss_not_found, name="dismiss_not_found"
    ),
    path("import/", views.import_chat_list, name="import"),
    path("read-plan/", views.read_plan, name="read_plan"),
    path("sends/", views.record_laptop_sends, name="record_sends"),
]
