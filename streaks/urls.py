from django.urls import path

from streaks import views

app_name = "streaks"

urlpatterns = [path("schedule/", views.schedule, name="schedule")]
