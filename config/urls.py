from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from accounts.views import LoginView
from config import pwa
from streaks.views import home

urlpatterns = [
    path("admin/", admin.site.urls),
    path("manifest.json", pwa.manifest, name="manifest"),
    path("sw.js", pwa.service_worker, name="service_worker"),
    path("offline/", pwa.offline, name="offline"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("accounts.urls")),
    path("inbox/", include("inbox.urls")),
    path("streaks/", include("streaks.urls")),
    path("", home, name="home"),
]
